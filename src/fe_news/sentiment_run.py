"""Score an article CSV with both sentiment methods; write the selected method into
sentiment_label / sentiment_score / sentiment_method.

The selected method is read from config/settings.json -> sentiment.selected_method and
is set only from the validation result (reports/SENTIMENT_VALIDATION_REPORT.md).
Rows that are not usable articles (no body) keep empty sentiment (explicit null).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import settings
from .sentiment import SENTIMENT_VERSION, FinBert, lm_sentiment


_FB = None


def _finbert():
    """One FinBERT instance per process (loading it costs seconds; scores do not depend on the instance)."""
    global _FB
    if _FB is None:
        _FB = FinBert()
    return _FB


def score_frame(df: pd.DataFrame, text_col: str, headline_col: str = "headline", use_finbert: bool = True,
                batch: int = 64, progress=None) -> pd.DataFrame:
    out = df.copy()
    has = out[text_col].fillna("").str.len() > 0
    lm = out[has].apply(lambda r: lm_sentiment(r[headline_col], r[text_col]), axis=1, result_type="expand")
    for c in ("sentiment_label", "sentiment_score", "lm_positive", "lm_negative"):
        out.loc[has, f"lm_{c}" if not c.startswith("lm_") else c] = lm[c]
    out = out.rename(columns={"lm_sentiment_label": "sentiment_lm_label", "lm_sentiment_score": "sentiment_lm_score"})
    if use_finbert:
        fb = _finbert()
        idx = list(out[has].index)
        res = []
        for i in range(0, len(idx), batch):
            part = idx[i:i + batch]
            res.extend(fb.articles([(out.at[j, headline_col], out.at[j, text_col]) for j in part]))
            if progress:
                progress(min(i + batch, len(idx)), len(idx))
        for j, r in zip(idx, res):
            out.at[j, "sentiment_finbert_label"] = r["sentiment_label"]
            out.at[j, "sentiment_finbert_score"] = r["sentiment_score"]
            out.at[j, "finbert_p_pos"] = r["finbert_p_pos"]
            out.at[j, "finbert_p_neg"] = r["finbert_p_neg"]
            out.at[j, "finbert_p_neu"] = r["finbert_p_neu"]
    sel = settings().get("sentiment", {}).get("selected_method", "")
    if sel in ("lm", "finbert") and f"sentiment_{sel}_label" in out.columns:
        out["sentiment_label"] = out[f"sentiment_{sel}_label"].fillna("")
        out["sentiment_score"] = out[f"sentiment_{sel}_score"]
        out["sentiment_method"] = out[f"sentiment_{sel}_label"].map(
            lambda v: f"{sel}|{SENTIMENT_VERSION}" if isinstance(v, str) and v else "")
    return out


def run(in_csv: Path, out_csv: Path, text_col: str = "article_body", use_finbert: bool = True, progress=None) -> dict:
    df = pd.read_csv(in_csv, dtype=str, keep_default_na=False)
    for c in ("sentiment_label", "sentiment_score", "sentiment_method"):
        if c in df.columns:
            df = df.drop(columns=c)
    out = score_frame(df, text_col, use_finbert=use_finbert, progress=progress)
    for c in ("sentiment_label", "sentiment_score", "sentiment_method"):
        if c not in out.columns:
            out[c] = ""
    out.to_csv(out_csv, index=False, encoding="utf-8-sig")
    return {"rows": len(out), "selected_method": settings().get("sentiment", {}).get("selected_method", ""),
            "lm": out.get("sentiment_lm_label", pd.Series(dtype=str)).value_counts().to_dict(),
            "finbert": out.get("sentiment_finbert_label", pd.Series(dtype=str)).value_counts().to_dict()}
