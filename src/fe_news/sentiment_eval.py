"""Step 15 sentiment-model validation harness (no final sentiment features here;
those are Step 17).

* classification_report(): per-class precision/recall/F1, confusion matrix, class
  distributions and predicted-neutral share (to detect neutral dominance /
  domain mismatch, the failure seen in the retired Bangla pilot).
* Long-article handling (documented, no silent truncation):
    headline_lead : headline + first paragraph(s) up to the model limit;
    chunked       : full text split into overlapping word windows
                    (max_words, stride); chunk probabilities averaged with
                    length weights; the headline is scored as its own chunk
                    with weight = max_words / 2 (headline emphasis).
  The original full text is never modified.
* score_with_transformers(): optional, requires `transformers` + `torch`, which
  are NOT installed in the project venv. It is not run until the human gold
  labels exist (running models without gold labels cannot validate anything).
"""

from __future__ import annotations

from collections import Counter

LABELS = ("positive", "negative", "neutral")


def classification_report(gold: list[str], pred: list[str], labels: tuple | None = LABELS) -> dict:
    """Per-class P/R/F1. labels=None derives the label set from gold | pred (use it for
    non-sentiment fields; the default sentiment LABELS would silently drop other classes)."""
    gold = [g.strip().lower() for g in gold]
    pred = [p.strip().lower() for p in pred]
    LABELS = tuple(sorted(set(gold) | set(pred))) if labels is None else labels  # noqa: N806
    cm = {g: {p: 0 for p in LABELS} for g in LABELS}
    for g, p in zip(gold, pred):
        if g in cm and p in cm[g]:
            cm[g][p] += 1
    per = {}
    for c in LABELS:
        tp = cm[c][c]
        fp = sum(cm[g][c] for g in LABELS if g != c)
        fn = sum(cm[c][p] for p in LABELS if p != c)
        pr = tp / (tp + fp) if tp + fp else None
        rc = tp / (tp + fn) if tp + fn else None
        per[c] = {"precision": pr, "recall": rc, "f1": (2 * pr * rc / (pr + rc)) if pr and rc else None,
                  "support": tp + fn}
    f1s = [v["f1"] or 0.0 for v in per.values()]
    n = len(gold)
    return {"n": n, "accuracy": sum(g == p for g, p in zip(gold, pred)) / n if n else None,
            "macro_f1": sum(f1s) / len(f1s), "per_class": per, "confusion_matrix": cm,
            "gold_distribution": dict(Counter(gold)), "pred_distribution": dict(Counter(pred)),
            "predicted_neutral_share": (Counter(pred)["neutral"] / n) if n else None}


def chunk_words(text: str, max_words: int = 300, stride: int = 250) -> list[str]:
    words = text.split()
    if len(words) <= max_words:
        return [" ".join(words)] if words else []
    out, i = [], 0
    while i < len(words):
        out.append(" ".join(words[i:i + max_words]))
        if i + max_words >= len(words):
            break
        i += stride
    return out


def aggregate(chunk_probs: list[dict], weights: list[float]) -> dict:
    tot = sum(weights) or 1.0
    avg = {lab: sum(p.get(lab, 0.0) * w for p, w in zip(chunk_probs, weights)) / tot for lab in LABELS}
    return {"label": max(avg, key=avg.get), "probs": avg}


def headline_lead(headline: str, body: str, max_words: int = 300) -> str:
    words = (headline + ". " + body).split()
    return " ".join(words[:max_words])


def score_with_transformers(model_name: str, items: list[tuple[str, str]], strategy: str = "chunked",
                            max_words: int = 300, stride: int = 250, label_map: dict | None = None) -> list[dict]:
    """items: (headline, body). Returns [{'label', 'probs', 'n_chunks'}]. Requires transformers/torch."""
    try:
        from transformers import pipeline  # type: ignore
    except ImportError as exc:  # explicit, never silent
        raise RuntimeError("transformers/torch are not installed in this environment; install them in a separate "
                           "environment for Step 15 model comparison") from exc
    clf = pipeline("text-classification", model=model_name, top_k=None, truncation=True)
    label_map = label_map or {}
    out = []
    for headline, body in items:
        if strategy == "headline_lead":
            texts, weights = [headline_lead(headline, body, max_words)], [1.0]
        else:
            chunks = chunk_words(body, max_words, stride)
            texts = [headline] + chunks
            weights = [max_words / 2] + [len(c.split()) for c in chunks]
        probs = []
        for res in clf(texts):
            d = {lab: 0.0 for lab in LABELS}
            for r in res:
                lab = label_map.get(r["label"], r["label"]).lower()
                if lab in d:
                    d[lab] = r["score"]
            probs.append(d)
        agg = aggregate(probs, weights)
        out.append({**agg, "n_chunks": len(texts)})
    return out
