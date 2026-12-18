"""Article-level sentiment (two candidate methods, chosen by validation).

Method "lm"  Loughran-McDonald finance lexicon (LM.csv bundled with pysentiment2
             0.1.1, MIT; dictionary (c) Loughran & McDonald, free for academic
             use). Tokens are matched case-insensitively; a positive word preceded
             within three tokens by a negator (no, not, none, neither, never,
             nobody) is not counted as positive (LM 2011 convention).
             score = (P - N) / (P + N), 0 when P + N = 0.
             label = positive if score >= +LM_THRESHOLD and P + N >= 2,
                     negative if score <= -LM_THRESHOLD and P + N >= 2, else neutral.
Method "finbert"  ProsusAI/finbert (BERT fine-tuned on Financial PhraseBank) run
             locally on CPU, inference only (no training or fine-tuning on FE text).
             Input = headline (weight 2) + the first FINBERT_MAX_SENTENCES sentences
             of the body, each truncated to 128 tokens. Probabilities are averaged
             with those weights. score = P(pos) - P(neg); label = argmax.

The text used is the article itself, so the sentiment is ARTICLE-level, not
target-specific: an article about several companies gets one score. This is a
documented limitation (docs/NEWS_FEATURE_ENGINEERING.md).

Thresholds were fixed before validation (not tuned on the validation sample).
"""

from __future__ import annotations

import csv
import os
import re
from functools import lru_cache

SENTIMENT_VERSION = "sentiment-1.0"
LM_THRESHOLD = 0.2
LM_MIN_HITS = 2
FINBERT_MODEL = "ProsusAI/finbert"
FINBERT_MAX_SENTENCES = 8
NEGATORS = {"no", "not", "none", "neither", "never", "nobody"}
_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'])")


@lru_cache(maxsize=1)
def lm_lexicon() -> tuple[frozenset, frozenset, str]:
    import pysentiment2
    p = os.path.join(os.path.dirname(pysentiment2.__file__), "static", "LM.csv")
    pos, neg = set(), set()
    with open(p, encoding="utf-8", errors="replace") as fh:
        for r in csv.DictReader(fh):
            w = r["Word"].strip().lower()
            if r["Positive"] not in ("0", ""):
                pos.add(w)
            if r["Negative"] not in ("0", ""):
                neg.add(w)
    return frozenset(pos), frozenset(neg), f"LM.csv via pysentiment2 {getattr(pysentiment2, '__version__', '0.1.1')}"


def lm_sentiment(headline: str, body: str = "") -> dict:
    pos, neg, _ = lm_lexicon()
    toks = [t.lower() for t in _TOKEN.findall(f"{headline or ''}. {body or ''}")]
    p = n = 0
    pos_words, neg_words = [], []
    for i, t in enumerate(toks):
        if t in pos:
            if any(x in NEGATORS for x in toks[max(0, i - 3): i]):
                continue
            p += 1
            pos_words.append(t)
        elif t in neg:
            n += 1
            neg_words.append(t)
    score = (p - n) / (p + n) if (p + n) else 0.0
    if p + n >= LM_MIN_HITS and score >= LM_THRESHOLD:
        label = "positive"
    elif p + n >= LM_MIN_HITS and score <= -LM_THRESHOLD:
        label = "negative"
    else:
        label = "neutral"
    return {"sentiment_label": label, "sentiment_score": round(score, 4), "lm_positive": p, "lm_negative": n,
            "lm_tokens": len(toks), "lm_evidence": " ".join(sorted(set(pos_words))[:6]) + " | " +
            " ".join(sorted(set(neg_words))[:6]), "sentiment_method": "lm"}


def split_sentences(body: str, k: int = FINBERT_MAX_SENTENCES) -> list[str]:
    paras = [x.strip() for x in re.split(r"\n+", body or "") if x.strip()]
    out = []
    for para in paras:
        for s in _SENT_SPLIT.split(para):
            s = s.strip()
            if len(s) >= 20:
                out.append(s)
            if len(out) >= k:
                return out
    return out


class FinBert:
    """Lazy FinBERT wrapper (CPU). Labels in the model config: positive / negative / neutral."""

    def __init__(self, model_name: str = FINBERT_MODEL, batch_size: int = 32):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name).eval()
        self.labels = [self.model.config.id2label[i].lower() for i in range(self.model.config.num_labels)]
        self.batch_size = batch_size
        self.model_name = model_name
        torch.set_num_threads(int(os.environ.get("FE_TORCH_THREADS", 0)) or max(1, (os.cpu_count() or 2) - 1))

    def probs(self, texts: list[str]) -> list[dict[str, float]]:
        """Length-sorted batching (D-24): texts are batched by token length so padding is minimal, then the
        results are returned in the original order. Padded positions are masked, so each text's probabilities
        are the same as with unsorted batching (to float rounding); only the speed changes."""
        lengths = [len(x) for x in self.tok(texts, truncation=True, max_length=128)["input_ids"]] if texts else []
        order = sorted(range(len(texts)), key=lambda k: lengths[k])
        res: list[dict[str, float] | None] = [None] * len(texts)
        for i in range(0, len(order), self.batch_size):
            idx = order[i:i + self.batch_size]
            enc = self.tok([texts[k] for k in idx], padding=True, truncation=True, max_length=128,
                           return_tensors="pt")
            with self.torch.no_grad():
                pr = self.torch.softmax(self.model(**enc).logits, dim=-1).tolist()
            for k, row in zip(idx, pr):
                res[k] = {self.labels[j]: row[j] for j in range(len(self.labels))}
        return res

    def article(self, headline: str, body: str) -> dict:
        return self.articles([(headline, body)])[0]

    def articles(self, items: list[tuple[str, str]]) -> list[dict]:
        units, owner, weight = [], [], []
        for k, (h, b) in enumerate(items):
            parts = ([(h, 2.0)] if h else []) + [(s, 1.0) for s in split_sentences(b)]
            if not parts:
                parts = [("", 1.0)]
            for txt, w in parts:
                units.append(txt[:1000])
                owner.append(k)
                weight.append(w)
        pr = self.probs(units)
        acc = [{"positive": 0.0, "negative": 0.0, "neutral": 0.0, "w": 0.0, "n": 0} for _ in items]
        for p, k, w in zip(pr, owner, weight):
            a = acc[k]
            for lab in ("positive", "negative", "neutral"):
                a[lab] += w * p.get(lab, 0.0)
            a["w"] += w
            a["n"] += 1
        res = []
        for a in acc:
            pp, pn, pz = (a[x] / a["w"] for x in ("positive", "negative", "neutral"))
            label = max((("positive", pp), ("negative", pn), ("neutral", pz)), key=lambda x: x[1])[0]
            res.append({"sentiment_label": label, "sentiment_score": round(pp - pn, 4), "finbert_p_pos": round(pp, 4),
                        "finbert_p_neg": round(pn, 4), "finbert_p_neu": round(pz, 4), "finbert_units": a["n"],
                        "sentiment_method": "finbert"})
        return res
