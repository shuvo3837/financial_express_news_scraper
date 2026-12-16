"""URL parsing, host normalisation, URL-family detection and canonicalisation.

Two identities are produced and kept separate (dedup Levels 1 and 2):

canonical_url  Level-1 identity. https, canonical host (no :80, www/root folded
               per host family), percent-decoded path without trailing slash,
               junk (%20, trailing spaces) removed, query and fragment dropped.
               Path FAMILY is preserved: /print/x, /public/print/x and
               /section/x stay distinct canonical URLs.
article_key    Level-2 identity across verified URL variants of one article:
               today host -> slug (print, public/print, public/section, section
               variants share it); online host -> slug; legacy -> date/id.
               Merging on article_key is a *candidate* merge; dedup.py confirms
               it with content evidence before marking records as duplicates.

The original URL string is never modified and is always carried alongside.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

TODAY = "today.thefinancialexpress.com.bd"
ONLINE = "thefinancialexpress.com.bd"
LEGACY = "www.thefinancialexpress-bd.com"
LEGACY_PRINT = "print.thefinancialexpress-bd.com"
EPAPER = "epaper.thefinancialexpress.com.bd"

HOST_MAP = {
    "today.thefinancialexpress.com.bd": ("today", TODAY),
    "www.today.thefinancialexpress.com.bd": ("today", TODAY),
    "thefinancialexpress.com.bd": ("online", ONLINE),
    "www.thefinancialexpress.com.bd": ("online", ONLINE),
    "www.thefinancialexpress-bd.com": ("legacy", LEGACY),
    "thefinancialexpress-bd.com": ("legacy", LEGACY),
    "print.thefinancialexpress-bd.com": ("legacy_print", LEGACY_PRINT),
    "epaper.thefinancialexpress.com.bd": ("epaper", EPAPER),
    "web.archive.org": ("wayback", "web.archive.org"),
}

ASSET_RX = re.compile(r"\.(?:jpe?g|png|gif|webp|svg|ico|bmp|css|js|map|json|xml|txt|pdf|woff2?|ttf|eot|otf|mp4|mp3|zip|rss)$", re.I)
ASSET_DIRS = {"uploads", "assets", "storage", "css", "js", "img", "images", "fonts", "template",
              "_next", "static", "cdn-cgi", "vendor", "plugins", "media", "thumbnails"}
TODAY_UTILITY = {"archive", "search", "page", "category", "author", "reporter", "tag", "tags", "login",
                 "register", "contact", "about", "privacy", "terms", "api", "rss", "feed", "sitemap",
                 "advertisement", "ads", "epaper", "e-paper", "home", "index.php", "photo", "photos",
                 "video", "videos", "gallery"}
ONLINE_UTILITY = TODAY_UTILITY | {"category", "reporter", "subcategory", "topic", "topics", "editor"}
EPOCH_RX = re.compile(r"-(\d{10})$")
LEGACY_RX = re.compile(r"^/(\d{4})/(\d{2})/(\d{2})/(\d+)(?:\.html)?(?:/(print|index\.php))?/?$")
WAYBACK_RX = re.compile(r"^https?://web\.archive\.org/web/(\d{4,14})([a-z_]*)/(.+)$", re.I)
EPOCH_MIN = int(datetime(2012, 1, 1, tzinfo=timezone.utc).timestamp())


@dataclass
class UrlInfo:
    original_url: str
    is_wayback: bool = False
    wayback_timestamp: str = ""
    host_raw: str = ""
    port: str = ""
    host_key: str = "other"
    host: str = ""
    path: str = ""
    query: str = ""
    url_family: str = "other"
    url_section: str = ""
    special_issue: str = ""
    slug: str = ""
    url_epoch: int | None = None
    legacy_date: str = ""
    legacy_id: str = ""
    canonical_url: str = ""
    article_key: str = ""
    is_article_candidate: bool = False
    candidate_reason: str = ""
    listing_date_param: str = ""
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["notes"] = ";".join(self.notes)
        return d


def _clean_path(path: str) -> str:
    p = unquote(path or "/")
    p = p.replace("\\", "/")
    p = re.sub(r"\s+$", "", p)          # trailing %20 / spaces seen in CDX
    p = re.sub(r"/{2,}", "/", p)
    if len(p) > 1:
        p = p.rstrip("/")
    return p or "/"


def plausible_epoch(value: int, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return EPOCH_MIN <= value <= int(now.timestamp()) + 3 * 86400


def parse_url(url: str) -> UrlInfo:
    info = UrlInfo(original_url=url)
    raw = (url or "").strip()
    m = WAYBACK_RX.match(raw)
    if m:
        info.is_wayback = True
        info.wayback_timestamp = m.group(1)
        raw = m.group(3)
        if not re.match(r"^https?://", raw, re.I):
            raw = "http://" + raw.lstrip("/")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I):
        raw = "https://" + raw.lstrip("/")
    try:
        sp = urlsplit(raw)
        port = sp.port
    except ValueError:
        info.notes.append("unparseable_url")
        return info
    host_raw = (sp.hostname or "").lower().rstrip(".")
    info.host_raw = sp.netloc.lower()
    info.port = str(port or "")
    key, host = HOST_MAP.get(host_raw, ("other", host_raw))
    info.host_key, info.host = key, host
    path = _clean_path(sp.path)
    info.path, info.query = path, sp.query
    if port and port not in (80, 443):
        info.notes.append(f"nonstandard_port:{port}")
    qd = re.search(r"(?:^|&)date=([0-9]{1,2}-[0-9]{1,2}-[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2})", sp.query)
    if qd:
        info.listing_date_param = qd.group(1)
    segs = [s for s in path.split("/") if s]
    lower = [s.lower() for s in segs]

    if key == "other" or key == "wayback":
        info.url_family = "external"
        info.canonical_url = f"https://{host}{path}"
        return info
    if key == "epaper":
        info.url_family = "epaper"
        info.canonical_url = f"https://{host}{path}"
        return info

    if ASSET_RX.search(path) or (lower and lower[0] in ASSET_DIRS) or (len(lower) > 1 and lower[0] == "public" and lower[1] in ASSET_DIRS) \
            or "template" in lower:
        info.url_family = "asset"
        info.canonical_url = f"https://{host}{path}"
        return info

    if key in ("today",):
        _parse_today(info, segs, lower)
    elif key == "online":
        _parse_online(info, segs, lower)
    elif key in ("legacy", "legacy_print"):
        _parse_legacy(info, path, segs, lower)

    if info.slug:
        em = EPOCH_RX.search(info.slug)
        if em and plausible_epoch(int(em.group(1))):
            info.url_epoch = int(em.group(1))
    if not info.canonical_url:
        info.canonical_url = f"https://{host}{path}"
    return info


def _parse_today(info: UrlInfo, segs: list[str], lower: list[str]) -> None:
    host = info.host
    if not segs:
        info.url_family = "root"
        return
    public = lower[0] == "public"
    core, core_l = (segs[1:], lower[1:]) if public else (segs, lower)
    if not core:
        info.url_family = "root"
        return
    if core_l[0] in TODAY_UTILITY:
        info.url_family = "archive" if core_l[0] == "archive" else "utility"
        return
    if core_l[0] == "print" and len(core) >= 2:
        info.url_family = "today_public_print" if public else "today_print"
        info.slug = core[-1]
    elif core_l[0] in ("special-issues", "special-issue", "special-supliment", "special-supplement") and len(core) >= 3:
        info.url_family = "today_special_issue"
        info.url_section = core_l[0]
        info.special_issue = core_l[1]
        info.slug = core[-1]
    elif core_l[0] in ("special-issues", "special-issue", "special-supliment", "special-supplement") and len(core) == 2:
        info.url_family = "listing"          # issue landing page, not an article (Step 14 pilot)
        info.url_section = core_l[0]
        info.special_issue = core_l[1]
        return
    elif len(core) == 2:
        info.url_family = "today_public_section" if public else "today_section_article"
        info.url_section = core_l[0]
        info.slug = core[1]
    elif len(core) == 1:
        info.url_family = "listing"
        info.url_section = core_l[0]
        return
    else:
        info.url_family = "today_deep_path"
        info.url_section = core_l[0]
        info.slug = core[-1]
        info.notes.append("unverified_deep_path")
    slug = info.slug.strip().lower()
    info.slug = slug
    prefix = "/public" if public else ""
    if info.url_family in ("today_print", "today_public_print"):
        info.canonical_url = f"https://{host}{prefix}/print/{slug}"
    elif info.url_family == "today_special_issue":
        info.canonical_url = f"https://{host}/{info.url_section}/{info.special_issue}/{slug}"
    else:
        info.canonical_url = f"https://{host}{prefix}/{info.url_section}/{slug}"
    info.article_key = f"today:{slug}"
    words = [w for w in EPOCH_RX.sub("", slug).split("-") if w]
    if len(words) >= 2 or info.url_family != "today_deep_path":
        info.is_article_candidate = True
        info.candidate_reason = info.url_family
    else:
        info.candidate_reason = "short_slug_uncertain"
        info.is_article_candidate = True  # preserved for review, not dropped


def _parse_online(info: UrlInfo, segs: list[str], lower: list[str]) -> None:
    host = info.host
    if not segs:
        info.url_family = "root"
        return
    if lower[0] in ONLINE_UTILITY:
        info.url_family = "utility" if lower[0] != "category" else "listing"
        return
    if len(segs) == 1:
        info.url_family = "listing" if "-" not in lower[0] else "online_single_segment"
        if info.url_family == "listing":
            info.url_section = lower[0]
            return
        info.notes.append("single_segment_slug_unverified")
    info.url_family = "online_article"
    info.url_section = lower[0] if len(segs) >= 2 else ""
    info.slug = lower[-1]
    info.canonical_url = f"https://{host}/" + "/".join(lower)
    info.article_key = f"online:{info.slug}"
    info.is_article_candidate = "-" in info.slug
    info.candidate_reason = "online_article" if info.is_article_candidate else "online_no_hyphen_slug"


def _parse_legacy(info: UrlInfo, path: str, segs: list[str], lower: list[str]) -> None:
    m = LEGACY_RX.match(path)
    if m:
        y, mo, d, aid, suffix = m.groups()
        info.url_family = "legacy_article_print" if suffix == "print" else "legacy_article"
        info.legacy_date = f"{y}-{mo}-{d}"
        info.legacy_id = aid
        info.canonical_url = f"https://{LEGACY}/{y}/{mo}/{d}/{aid}"
        info.article_key = f"legacy:{y}-{mo}-{d}/{aid}"
        info.is_article_candidate = True
        info.candidate_reason = info.url_family
        if suffix == "index.php":
            info.notes.append("index_php_variant")
        return
    # 2007-2013 PHP generation: /more.php?news_id=N&date=YYYY-MM-DD (article),
    # /print_view.php?news_id=N&date=... (print variant of the same article),
    # /innerpage.php?page_category_id=N&date=... (section listing).
    # news_id is a site-wide increasing id (Step 13 check: 2,684 ids, 2 seen with two dates).
    if lower and lower[0] in ("more.php", "print_view.php", "m_more.php"):
        nid = re.search(r"news_id=(\d+)", info.query)
        if nid:
            dm = re.search(r"date=(\d{4})-(\d{2})-(\d{2})", info.query)
            if dm and "2005" <= dm.group(1) <= "2016" and "01" <= dm.group(2) <= "12" and "01" <= dm.group(3) <= "31":
                info.legacy_date = "-".join(dm.groups())
            elif dm or "date=" in info.query:
                info.notes.append("legacy_query_date_invalid")
            info.legacy_id = nid.group(1)
            is_print = lower[0] == "print_view.php"
            info.url_family = "legacy_php_print" if is_print else "legacy_php_article"
            info.canonical_url = f"https://{LEGACY}/{'print_view.php' if is_print else 'more.php'}?news_id={nid.group(1)}"
            info.article_key = f"legacy_php:{nid.group(1)}"
            info.is_article_candidate = True
            info.candidate_reason = info.url_family
            return
    if lower and lower[0] in ("innerpage.php", "m_innerpage.php"):
        info.url_family = "listing"
        dm = re.search(r"date=(\d{4}-\d{2}-\d{2})", info.query)
        info.legacy_date = dm.group(1) if dm else ""
        return
    if not segs:
        info.url_family = "root"
        return
    if re.match(r"^\d+&date=", path.lstrip("/")) or re.match(r"^/\d+$", path):
        info.url_family = "legacy_numeric_uncertain"
        info.is_article_candidate = True
        info.candidate_reason = "legacy_numeric_unverified"
        info.article_key = f"legacy_num:{segs[0].split('&')[0]}"
        return
    if "ref=" in info.query:
        gen3 = _parse_legacy_ref(info)
        if gen3:
            return
    if lower[0] in ("old",) or "ref=" in info.query:
        info.url_family = "legacy_old_query"
        info.is_article_candidate = True
        info.candidate_reason = "legacy_old_query_unverified"
        info.article_key = f"legacy_old:{info.query or path}"
        return
    if re.match(r"^/\d{4}/\d{2}/\d{2}(/index\.php)?$", path):
        info.url_family = "legacy_day_index"
        info.legacy_date = "-".join(segs[:3])
        return
    info.url_family = "legacy_other"


LEGACY_REF_RX = re.compile(r"^20_(\d{2})_(\d{2})_(\d{2})(?:_(\d+))?(?:_(\d+))?(?:_(\d+))?$")


def _parse_legacy_ref(info: UrlInfo) -> bool:
    """Third legacy generation (Sep 2012 - late 2013): index.php?ref=<base64("20_MM_DD_YY_<flag>_<cat>_<news_id>")>.
    news_id continues the more.php id sequence, so the article key is shared: legacy_php:<news_id>.
    Without a news_id the URL is a day/category index (listing)."""
    import base64
    from urllib.parse import parse_qs, unquote
    ref = (parse_qs(info.query).get("ref") or [""])[0]
    ref = unquote(ref).strip()
    try:
        dec = base64.b64decode(ref + "=" * (-len(ref) % 4)).decode("ascii")
    except Exception:
        return False
    m = LEGACY_REF_RX.match(dec)
    if not m:
        return False
    mo, d, yy, _flag, cat, nid = m.groups()
    day = f"20{yy}-{mo}-{d}"
    valid = "01" <= mo <= "12" and "01" <= d <= "31"
    if not nid:
        info.url_family = "listing"
        info.legacy_date = day if valid else ""
        return True
    is_print = info.path.lower().rstrip("/").endswith("print.php")
    info.url_family = "legacy_ref_print" if is_print else "legacy_ref_article"
    info.legacy_id = nid
    info.legacy_date = day if valid else ""
    if not valid:
        info.notes.append("legacy_ref_date_invalid")
    enc = base64.b64encode(dec.encode("ascii")).decode("ascii")
    info.canonical_url = f"https://{LEGACY}/{'print.php' if is_print else 'index.php'}?ref={enc}"
    info.article_key = f"legacy_php:{nid}"
    info.is_article_candidate = True
    info.candidate_reason = info.url_family
    return True


def epoch_to_iso(epoch: int | None) -> tuple[str, str]:
    """Return (UTC ISO, Asia/Dhaka ISO) for a URL epoch; empty strings if None."""
    if epoch is None:
        return "", ""
    from zoneinfo import ZoneInfo
    dt = datetime.fromtimestamp(epoch, tz=timezone.utc)
    return dt.isoformat(), dt.astimezone(ZoneInfo("Asia/Dhaka")).isoformat()


def wayback_capture_iso(ts: str) -> str:
    if not ts or len(ts) < 8:
        return ""
    ts = ts.ljust(14, "0")[:14]
    try:
        return datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return ""


def wayback_url(original: str, timestamp: str) -> str:
    """Raw-HTML (id_) Wayback URL: no toolbar, no URL rewriting."""
    return f"https://web.archive.org/web/{timestamp}id_/{original}"
