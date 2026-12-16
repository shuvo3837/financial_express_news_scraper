"""HTML -> article fields, one parser per verified page layout.

Layouts (detected from markup, not from the URL):
  today_print    today host /print/ and /public/print/ pages: h1.single-heading,
                 byline <p> with author span + clock span, body in #myText.
  today_section  today host section pages: #post-content > .breadcrumb (section),
                 .head-section (h1 + byline), body = first text div after #post-image.
  online_next    online host (Next.js): JSON-LD NewsArticle (datePublished UTC,
                 articleSection), meta article:author, body in .article-body.
  legacy_bd      thefinancialexpress-bd.com (2012-2016, via Wayback id_):
                 #hl2 headline, #hl1 kicker, #rpt reporter, #news_publish_time,
                 body in #newsDtl, section in <title> "Headline | SECTION | ...".
  generic        fallback (h1 + <p> + meta); always flagged for review.

Every date keeps its source. Archive capture time and URL epoch are separate
inputs and are never written into publication_* fields.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from .dates import parse_date_text, looks_like_date
from .textnorm import normalize_text
from .urls import UrlInfo, epoch_to_iso, wayback_capture_iso

EXTRACTOR_VERSION = "extract-1.4"
PUBLISHER_NAMES = {"the financial express", "financial express", "today the financial express", "fe", "thefinancialexpress"}
JUNK_PARAGRAPHS = {"share if you like", "share", "first page", "/ first page", "print", "comments"}
SECTION_LABELS = {  # breadcrumb / title label -> URL-style slug
    "first page": "first-page", "last page": "last-page", "stock & corporate": "stock-corporate",
    "stock and corporate": "stock-corporate", "trade & market": "trade-market", "trade and market": "trade-market",
    "editorial": "editorial", "views & opinion": "views-opinion", "views & reviews": "views-reviews",
    "metro / news": "metro-news", "metro news": "metro-news", "politics & policies": "politics-policies",
    "world": "world", "country": "country", "sports": "sports", "features & analysis": "features-analysis",
    "trade & commodities": "trade-commodities", "national": "national", "economy": "economy",
    "stock": "stock", "trade": "trade", "views": "views", "education & youth": "education-youth",
    "lifestyle": "lifestyle", "tech express": "tech-express", "reviews & previews": "reviews-previews",
}


def _txt(node: Tag | None) -> str:
    if node is None:
        return ""
    return normalize_text(node.get_text(" ", strip=True))


def _fix_headline(value: str) -> str:
    # FE listing/section templates leak backslash-escaped quotes: "SoCBs\' cost"
    value = value.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")
    return normalize_text(value)


def _section_slug(label: str) -> str:
    lab = normalize_text(label).strip(" /|").lower()
    lab = re.sub(r"^/\s*", "", lab)
    return SECTION_LABELS.get(lab, re.sub(r"[^a-z0-9]+", "-", lab).strip("-"))


def _paragraphs(node: Tag) -> list[str]:
    """Paragraph texts from a body node, splitting <br> runs, removing furniture."""
    for junk in node.select("script,style,ins,iframe,noscript,form,button,.post-share,.adsbygoogle,figure figcaption"):
        junk.decompose()
    html = str(node)
    html = re.sub(r"(?i)<br\s*/?>", "\n", html)
    html = re.sub(r"(?i)</(p|div|h[1-6]|li|blockquote)>", "\n\n", html)
    text = BeautifulSoup(html, "html.parser").get_text("")
    out = []
    for para in re.split(r"\n\s*\n|\n", text):
        # FE templates leak backslash-escaped quotes into text ("country\\'s"); never genuine in news copy
        p = normalize_text(para.replace("\\'", "'").replace('\\"', '"'))
        low = p.lower()
        if not p or low in JUNK_PARAGRAPHS:
            continue
        if low.startswith("[email") or "@thefinancialexpress.com.bd" in low or re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", low):
            continue
        if p in ("�", "?"):
            continue
        out.append(p)
    # drop exact consecutive duplicates
    dedup = []
    for p in out:
        if not dedup or dedup[-1] != p:
            dedup.append(p)
    return dedup


def detect_layout(soup: BeautifulSoup) -> str:
    if soup.select_one("#post-content .head-section"):
        return "today_section"
    if soup.select_one("#myText") and soup.select_one("h1.single-heading"):
        return "today_print"
    if soup.select_one("#hl2") and (soup.select_one("#newsDtl") or soup.select_one("#news_publish_time")):
        return "legacy_bd"
    if soup.select_one(".detailsNewsPanel .detailsNewsHl2"):
        return "legacy_ref"
    lt = soup.select_one("#lead_title")
    if lt is not None and lt.find("a", href=re.compile(r"more\.php\?news_id=")):
        return "legacy_php"
    if soup.select_one(".article-body") or _jsonld_article(soup):
        return "online_next"
    return "generic"


def _jsonld_article(soup: BeautifulSoup) -> dict | None:
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(s.string or s.get_text() or "")
        except (json.JSONDecodeError, TypeError):
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            if isinstance(it, dict) and str(it.get("@type", "")).lower() in ("newsarticle", "article", "reportagenewsarticle"):
                return it
    return None


def _meta(soup: BeautifulSoup, **attrs) -> str:
    tag = soup.find("meta", attrs=attrs)
    return normalize_text(tag.get("content")) if tag and tag.get("content") else ""


def _split_byline(p: Tag) -> tuple[str, str, str]:
    """today layouts: <p><span>[user icon] AUTHOR | </span><span>[clock] DATE</span></p>.
    Returns (raw_byline, author, date_text). Dates are never returned as author."""
    raw = _txt(p)
    author, date_text = "", ""
    for span in p.find_all("span", recursive=True):
        st = _txt(span)
        if not st:
            continue
        if span.find("i", class_=re.compile("clock")) or looks_like_date(st):
            date_text = date_text or st
            continue
        if span.find("i", class_=re.compile("user")) or "|" in st:
            cand = normalize_text(st.split("|")[0]).strip(" |:-")
            if cand and not looks_like_date(cand):
                author = author or cand
    if not date_text and looks_like_date(raw):
        date_text = raw
    return raw, author, date_text


BYLINE_CONNECTORS = {"of", "and", "from", "in", "the", "by", "for", "with", "&"}


def _looks_like_byline(p: str) -> bool:
    """Short title-case line such as 'FE Report', 'Mahmudur Rahman', 'FE Correspondent, Khulna'."""
    words = p.replace(",", " ").split()
    if not words or len(p) > 60 or len(words) > 8 or p.rstrip().endswith((".", "?", "!", '"', "'")):
        return False
    return all(w[0].isupper() or w.lower() in BYLINE_CONNECTORS for w in words if w[0].isalpha())


def _clean_author(a: str) -> str:
    a = normalize_text(a).strip(" |:-,")
    if not a or a.lower() in PUBLISHER_NAMES or looks_like_date(a):
        return ""
    return a


def extract_article(html: str, info: UrlInfo, http_status: int | None = None,
                    capture_timestamp: str = "", final_url: str = "") -> dict[str, Any]:
    soup = BeautifulSoup(html or "", "html.parser")
    layout = detect_layout(soup)
    rec: dict[str, Any] = {
        "layout": layout, "extractor_version": EXTRACTOR_VERSION,
        "headline": "", "kicker": "", "raw_byline": "", "author": "", "author_source": "",
        "publication_date": "", "publication_time": "", "publication_datetime": "",
        "publication_datetime_utc": "", "date_source": "", "time_source": "", "date_raw": "",
        "date_format": "", "time_placeholder_seen": False, "weekday_mismatch": False,
        "page_modified_datetime": "", "page_section": "", "section_source": "",
        "canonical_link": "", "page_title": _txt(soup.title) if soup.title else "",
        "full_article_text": "", "paragraph_count": 0,
    }
    errors: list[str] = []
    date_text = ""
    body_node = None

    if layout == "today_print":
        h = soup.select_one("h1.single-heading")
        rec["headline"] = _fix_headline(_txt(h))
        byline_p = h.find_next("p") if h else None
        if byline_p is not None:
            rec["raw_byline"], author, date_text = _split_byline(byline_p)
            rec["author"], rec["author_source"] = _clean_author(author), "byline_span" if author else ""
        body_node = soup.select_one("#myText")
        rec["date_source"] = "page_byline_print"
    elif layout == "today_section":
        pc = soup.select_one("#post-content")
        hs = pc.select_one(".head-section")
        rec["headline"] = _fix_headline(_txt(hs.select_one("h1")))
        bp = hs.find("p")
        if bp is not None:
            rec["raw_byline"], author, date_text = _split_byline(bp)
            rec["author"], rec["author_source"] = _clean_author(author), "byline_span" if author else ""
        bc = pc.select_one(".breadcrumb")
        if bc is not None:
            labels = [normalize_text(p.get_text(" ", strip=True)) for p in bc.find_all("p")]
            labels = [l for l in labels if l.strip(" /")]
            if labels:
                rec["page_section"], rec["section_source"] = _section_slug(labels[-1]), "breadcrumb"
        img = pc.select_one("#post-image")
        for sib in (img.find_next_siblings() if img is not None else pc.find_all("div", recursive=False)):
            if sib.name == "div" and "breadcrumb" not in (sib.get("class") or []) and "head-section" not in (sib.get("class") or []) \
                    and len(sib.get_text(strip=True)) > 40:
                body_node = sib
                break
        rec["date_source"] = "page_byline_section"
    elif layout == "legacy_bd":
        rec["headline"] = _fix_headline(_txt(soup.select_one("#hl2")))
        rec["kicker"] = _txt(soup.select_one("#hl1"))
        rpt = _txt(soup.select_one("#rpt"))
        rec["raw_byline"] = rpt
        rec["author"], rec["author_source"] = _clean_author(rpt), "legacy_rpt" if _clean_author(rpt) else ""
        date_text = _txt(soup.select_one("#news_publish_time"))
        rec["raw_byline"] = " | ".join(x for x in (rpt, date_text) if x)
        body_node = soup.select_one("#newsDtl")
        title = rec["page_title"]
        parts = [p.strip() for p in title.split("|")]
        if len(parts) >= 3:
            rec["page_section"], rec["section_source"] = _section_slug(parts[-2]), "title"
        rec["date_source"] = "page_legacy_publish_time"
    elif layout == "legacy_php":
        # 2007-2013 PHP generation (more.php?news_id=N). Verified on Step 14 pilot pages.
        lt = soup.select_one("#lead_title")
        rec["headline"] = _fix_headline(_txt(lt.find("a")))
        sec_h2 = lt.find_previous("h2")
        if sec_h2 is not None and sec_h2.find_parent("a", href=re.compile(r"innerpage\.php")):
            rec["page_section"], rec["section_source"] = _section_slug(_txt(sec_h2)), "legacy_section_heading"
        # edition date printed in the page ribbon: "... REGD NO DA 1589 | Dhaka, Wednesday April 11 2012"
        rib = soup.find(string=re.compile(r"REGD NO"))
        date_text = normalize_text(rib.parent.get_text(" ", strip=True)) if rib is not None else ""
        rec["date_source"] = "page_edition_ribbon"
        body_node = lt.find_next_sibling("div")
        if body_node is not None:
            for ad in body_node.find_all("div"):
                if ad.find("script") is not None:
                    ad.decompose()
    elif layout == "legacy_ref":
        # Sep 2012 - late 2013 generation (index.php?ref=<base64>). Verified on Step 14 supplementary pilot.
        panel = soup.select_one(".detailsNewsPanel")
        rec["headline"] = _fix_headline(_txt(panel.select_one(".detailsNewsHl2")))
        rec["kicker"] = _txt(panel.select_one(".detailsNewsHl1"))
        date_text = _txt(panel.select_one(".detailsNewsPublishDate"))
        rec["date_source"] = "page_legacy_published_line"
        if not date_text:
            # Sep-Oct 2012 pages lack the "Published :" line; the edition ribbon equals it on every
            # page that has both (supplementary pilot 5/5) and differs from the capture date.
            rib = soup.find(string=re.compile(r"REGD NO"))
            date_text = normalize_text(rib.parent.get_text(" ", strip=True)) if rib is not None else ""
            rec["date_source"] = "page_edition_ribbon"
        menu = soup.select_one(".menuName.topMenu a")
        if menu is not None:
            rec["page_section"], rec["section_source"] = _section_slug(_txt(menu)), "legacy_menu_heading"
        body_node = panel.select_one(".detailsNewsDtl")
        if body_node is not None:
            for ad in body_node.find_all("div"):
                if ad.find("script") is not None:
                    ad.decompose()
    elif layout == "online_next":
        ld = _jsonld_article(soup) or {}
        h = soup.find("h1")
        rec["headline"] = _fix_headline(_txt(h) or normalize_text(ld.get("headline") or ld.get("title") or ""))
        author = _meta(soup, property="article:author")
        if not author and isinstance(ld.get("author"), dict):
            author = ld["author"].get("name", "")
        rec["raw_byline"] = author
        rec["author"], rec["author_source"] = _clean_author(author), "meta_article_author" if _clean_author(author) else ""
        date_text = ld.get("datePublished") or _meta(soup, property="article:published_time")
        rec["date_source"] = "jsonld_datePublished" if ld.get("datePublished") else "meta_article_published_time"
        rec["page_modified_datetime"] = ld.get("dateModified") or _meta(soup, property="article:modified_time")
        if ld.get("articleSection"):
            rec["page_section"], rec["section_source"] = _section_slug(str(ld["articleSection"])), "jsonld_articleSection"
        body_node = soup.select_one(".article-body")
    else:
        h = soup.find("h1")
        rec["headline"] = _fix_headline(_txt(h) or _meta(soup, property="og:title"))
        for attrs, src in (({"property": "article:published_time"}, "meta_article_published_time"),
                           ({"name": "pubdate"}, "meta_pubdate"), ({"name": "date"}, "meta_date")):
            v = _meta(soup, **attrs)
            if v:
                date_text, rec["date_source"] = v, src
                break
        body_node = soup.find("article") or soup.find("main")
        errors.append("generic_layout_needs_review")

    can = soup.find("link", rel="canonical")
    rec["canonical_link"] = can.get("href", "").strip() if can else _meta(soup, property="og:url")

    # ---- dates (page-derived only)
    pd_ = parse_date_text(date_text) if date_text else None
    if pd_ is None and layout in ("today_print", "today_section") and rec["raw_byline"]:
        pd_ = parse_date_text(rec["raw_byline"])
    if pd_ is not None:
        rec["publication_date"] = pd_.date.isoformat()
        rec["date_raw"], rec["date_format"] = pd_.raw, pd_.fmt
        rec["time_placeholder_seen"] = pd_.time_is_placeholder
        rec["weekday_mismatch"] = pd_.weekday_mismatch
        if pd_.time is not None:
            rec["publication_time"] = pd_.time.isoformat()
            rec["publication_datetime"] = pd_.dhaka_datetime.isoformat()
            rec["publication_datetime_utc"] = pd_.utc_datetime.isoformat() if pd_.utc_datetime else ""
            rec["time_source"] = rec["date_source"] + (":utc_converted_to_asia_dhaka" if pd_.tz_source == "explicit_offset"
                                                       else ":assumed_asia_dhaka")
        else:
            rec["time_source"] = "placeholder_midnight_ignored" if pd_.time_is_placeholder else "not_provided"
    else:
        rec["date_source"] = "missing"
        rec["time_source"] = "missing"
        errors.append("publication_date_missing")

    # ---- body
    paras = _paragraphs(body_node) if body_node is not None else []
    if layout in ("legacy_php", "legacy_ref") and paras and _looks_like_byline(paras[0]):
        rec["raw_byline"] = paras[0]
        rec["author"] = _clean_author(paras[0])
        rec["author_source"] = "legacy_first_line" if rec["author"] else ""
        paras = paras[1:]
    if layout == "online_next" and len(" ".join(paras)) < 80 and soup.select(".article-body p"):
        paras = [normalize_text(p.get_text(" ", strip=True)) for p in soup.select(".article-body p") if p.get_text(strip=True)]
    body = "\n\n".join(paras)
    rec["full_article_text"] = body
    rec["paragraph_count"] = len(paras)
    if not rec["headline"]:
        errors.append("headline_missing")
    if len(body) < 120:
        errors.append("body_short_or_missing")

    # ---- section
    if not rec["page_section"] and info.url_section:
        rec["page_section"], rec["section_source"] = info.url_section, "url_path"
    if info.special_issue:
        rec["page_section"], rec["section_source"] = "special-issues", "url_path"

    # ---- URL / archive provenance (separate fields; never publication date)
    utc_iso, dhaka_iso = epoch_to_iso(info.url_epoch)
    rec.update({
        "url_timestamp": info.url_epoch if info.url_epoch is not None else "",
        "url_timestamp_datetime_utc": utc_iso, "url_timestamp_datetime_dhaka": dhaka_iso,
        "archive_capture_timestamp": capture_timestamp or "",
        "archive_capture_datetime": wayback_capture_iso(capture_timestamp) if capture_timestamp else "",
        "http_status": http_status if http_status is not None else "",
        "final_url": final_url,
    })
    if not errors:
        status = "ok"
    elif "headline_missing" in errors and "body_short_or_missing" in errors:
        status = "failed"
    else:
        status = "partial"
    rec["extraction_status"] = status
    rec["extraction_error"] = ";".join(errors)
    rec["article_text_length"] = len(body)
    rec["body_sha1"] = hashlib.sha1(body.encode("utf-8")).hexdigest() if body else ""
    return rec
