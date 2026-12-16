"""Resumable Wayback CDX inventory.

One batch = (host, matchType, calendar month). Each batch:
  * is skipped if already 'done' (resume after interruption);
  * follows showResumeKey pagination so no batch is silently truncated;
  * saves the raw CDX response (gzip) under data/raw/cdx/<host>/<YYYYMM>_pN.txt.gz;
  * registers every row (original URL string preserved) into the registry;
  * on HTTP 429/5xx or network failure retries with exponential backoff + jitter;
    a batch that still fails is recorded as 'failed' with its error and is NOT
    treated as an empty month. Re-running retries failed batches.

capture timestamps are Wayback SNAPSHOT times, never publication times.
"""

from __future__ import annotations

import gzip
import logging
import sqlite3
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from . import project_path, settings
from .httpclient import PoliteClient
from .inventory import register_url
from .registry import now

log = logging.getLogger("fe_news.cdx")


def months(start: str, end: str) -> list[str]:
    sy, sm = map(int, start.split("-"))
    if end == "latest":
        t = date.today()
        ey, em = t.year, t.month
    else:
        ey, em = map(int, end.split("-"))
    out = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def batch_id(host: str, match_type: str, period: str) -> str:
    return f"{host}|{match_type}|{period}"


def query_params(host: str, match_type: str, period: str, cfg: dict, resume_key: str | None = None) -> dict:
    p = {"url": host, "matchType": match_type, "from": period, "to": period,
         "output": "json", "fl": ",".join(cfg["fields"]), "limit": str(cfg["page_limit"]),
         "showResumeKey": "true"}
    if resume_key:
        p["resumeKey"] = resume_key
    params = list(p.items()) + [("filter", f) for f in cfg.get("server_side_filters", [])]
    return params


def run_batch(con: sqlite3.Connection, client: PoliteClient, host: str, match_type: str, period: str,
              force: bool = False) -> dict:
    import json
    cfg = settings()["cdx"]
    bid = batch_id(host, match_type, period)
    prev = con.execute("SELECT status FROM cdx_batches WHERE batch_id=?", (bid,)).fetchone()
    if prev and prev["status"] == "done" and not force:
        return {"batch": bid, "skipped": True}
    raw_dir = project_path(settings()["paths"]["raw_cdx"]) / host
    raw_dir.mkdir(parents=True, exist_ok=True)
    resume, page, total_rows, attempts_total = None, 0, 0, 0
    first_query = ""
    while True:
        page += 1
        params = query_params(host, match_type, period, cfg, resume)
        qurl = cfg["endpoint"] + "?" + urlencode(params)
        first_query = first_query or qurl
        res = client.get(qurl, check_robots=False, timeout=settings()["http"]["cdx_timeout_seconds"])
        attempts_total += res.attempts
        if not res.ok:
            con.execute("""INSERT OR REPLACE INTO cdx_batches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (bid, host, match_type, period, first_query, "failed", total_rows, page - 1, res.status,
                         attempts_total, (res.error or "")[:500] + (f" (failed on page {page})" if page > 1 else ""),
                         str(raw_dir), now()))
            con.commit()
            return {"batch": bid, "ok": False, "status": res.status, "error": res.error, "rows_before_failure": total_rows}
        raw_path = raw_dir / f"{period}_{match_type}_p{page}.json.gz"
        with gzip.open(raw_path, "wt", encoding="utf-8") as fh:
            fh.write(res.text)
        try:
            data = json.loads(res.text) if res.text.strip() else []
        except json.JSONDecodeError as exc:
            con.execute("""INSERT OR REPLACE INTO cdx_batches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (bid, host, match_type, period, first_query, "failed", total_rows, page, res.status,
                         attempts_total, f"invalid JSON: {exc}", str(raw_path), now()))
            con.commit()
            return {"batch": bid, "ok": False, "error": "invalid_json"}
        resume = None
        rows = data[1:] if data and data[0] and data[0][0] == cfg["fields"][0] else data
        # resume key convention: [...rows, [], [resumeKey]]
        if len(rows) >= 2 and rows[-2] == [] and len(rows[-1]) == 1:
            resume = rows[-1][0]
            rows = rows[:-2]
        fields = cfg["fields"]
        for r in rows:
            if len(r) != len(fields):
                continue
            rec = dict(zip(fields, r))
            register_url(con, rec["original"], "wayback_cdx", bid, rec["timestamp"], rec["statuscode"],
                         rec["mimetype"], rec.get("digest", ""))
        total_rows += len(rows)
        con.commit()
        if not resume:
            break
    con.execute("""INSERT OR REPLACE INTO cdx_batches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (bid, host, match_type, period, first_query, "done", total_rows, page, 200, attempts_total, "",
                 str(raw_dir), now()))
    con.commit()
    return {"batch": bid, "ok": True, "rows": total_rows, "pages": page}


def run_targets(con: sqlite3.Connection, hosts: list[str] | None = None, start: str | None = None,
                end: str | None = None, max_batches: int | None = None, force: bool = False) -> list[dict]:
    cfg = settings()["cdx"]
    client = PoliteClient("cdx_delay_seconds", timeout=settings()["http"]["cdx_timeout_seconds"])
    out = []
    done = 0
    for t in cfg["targets"]:
        if hosts and t["host"] not in hosts:
            continue
        for period in months(start or t["from"], end or t["to"]):
            if max_batches is not None and done >= max_batches:
                return out
            r = run_batch(con, client, t["host"], t["match_type"], period, force)
            out.append(r)
            if not r.get("skipped"):
                done += 1
                log.info("CDX %s -> %s", r["batch"], {k: v for k, v in r.items() if k != "batch"})
    return out


def export_batch_logs(con: sqlite3.Connection, out_dir: Path) -> dict:
    import csv
    out_dir.mkdir(parents=True, exist_ok=True)
    cur = con.execute("SELECT * FROM cdx_batches ORDER BY host, period")
    cols = [d[0] for d in cur.description]
    rows = [list(r) for r in cur]
    with open(out_dir / "cdx_batch_log.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
    failed = [r for r in rows if r[cols.index("status")] != "done"]
    with open(out_dir / "cdx_failed_queries.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(failed)
    return {"batches": len(rows), "failed": len(failed)}
