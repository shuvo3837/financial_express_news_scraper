# audit_date_param.py   → python audit_date_param.py
import pandas as pd
from urllib.parse import urlsplit, parse_qs

df = pd.read_csv("data/interim/cdx_inventory_2012_2026.csv", dtype=str).fillna("")
df["canon"] = (df["original"].str.replace(":80", "", regex=False)
                             .str.replace("http://", "https://", regex=False))
df = df.drop_duplicates("canon").copy()

def parts(u):
    p = urlsplit(u); q = parse_qs(p.query)
    segs = [s for s in p.path.split("/") if s]
    return pd.Series({"path": p.path.rstrip("/"), "n_seg": len(segs),
                      "first": segs[0] if segs else "",
                      "date_q": (q.get("date") or [""])[0]})

df = pd.concat([df, df["canon"].apply(parts)], axis=1)
img = df["path"].str.contains(r"/uploads/|\.(?:jpg|jpeg|png|gif|webp)$", regex=True)
d = df[~img].copy()
print("images dropped:", img.sum(), "| remaining:", len(d))

art = d[d["n_seg"] >= 2].copy()
art["art_key"] = "https://today.thefinancialexpress.com.bd" + art["path"]
print("article rows:", len(art), "| UNIQUE articles (query stripped):", art["art_key"].nunique())
art = art.drop_duplicates("art_key")

ep = art["path"].str.extract(r"-(\d{10})$")[0].dropna().astype("int64")
edition = pd.to_datetime(ep, unit="s", utc=True).dt.tz_convert("Asia/Dhaka") + pd.Timedelta(hours=10)
art.loc[ep.index, "edition_year"] = edition.dt.year
print("\nwith epoch:", len(ep), "| slug-only:", len(art) - len(ep))
print("\nedition year (all sections):\n", edition.dt.year.value_counts().sort_index().to_string())

secs = ["stock-corporate", "trade-market", "first-page", "last-page"]
print("\nsection x edition_year:\n",
      pd.crosstab(art["first"], art["edition_year"]).reindex(secs).fillna(0).astype(int).to_string())

lst = d[(d["n_seg"] == 1) & (d["date_q"] != "")].copy()
lst["list_date"] = pd.to_datetime(lst["date_q"], errors="coerce")
print("\nsection listings with ?date= :", len(lst))
print(lst["first"].value_counts().head(15).to_string())
print("list_date by year:\n", lst["list_date"].dt.year.value_counts().sort_index().to_string())
print("earliest/latest:", lst["list_date"].min(), lst["list_date"].max())

for sec in ["stock-corporate", "trade-market"]:
    print(f"\n-- {sec} sample --")
    for u in art.loc[art["first"] == sec, "art_key"].sample(6, random_state=1):
        print(" ", u)