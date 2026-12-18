"""Merge two blind annotation passes + adjudication into final labels, and evaluate.

Used for both the development sample (data/annotated/work/) and the held-out sample
(data/annotated/work/holdout/). Input files in `work`:
  ai_annotator_1.csv, ai_annotator_2.csv   blind passes (ann_id + FIELDS + sentiment_confidence + notes)
  adjudication.csv                         final_* for every ann_id where the passes differed
  annotation_sample_key<suffix>.csv        sample key (article ids, frozen automated tags, full text)
  annotation_sample_model_scores.csv       optional: sentiment_lm_label / sentiment_finbert_label per ann_id

Outputs: the merged label CSV (one row per article, provenance per column) and a JSON with
AI-AI agreement, classifier metrics (frozen tags AND current tagger) and sentiment metrics.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .annotation_eval import FIELDS, _set, agreement, disagreements, evaluate_classifier, evaluate_sentiment, load

LABEL_SOURCE = ("AI annotation: two independent Claude passes + Claude adjudication ({date}). "
                "NOT human-reviewed.")


def merge(a1: pd.DataFrame, a2: pd.DataFrame, adj: pd.DataFrame | None) -> pd.DataFrame:
    final = pd.DataFrame(index=a1.index)
    for f in FIELDS:
        if f.endswith("_tags"):  # set comparison, canonical order (as disagreements() does)
            same = pd.Series([_set(x) == _set(y) for x, y in zip(a1[f], a2[f])], index=a1.index)
            canon = a1[f].map(lambda v: ";".join(sorted(_set(v))))
            final[f"final_{f}"] = canon.where(same, "")
        else:
            final[f"final_{f}"] = a1[f].where(a1[f] == a2[f], "")
    adj = adj if adj is not None else pd.DataFrame(columns=["adjudication_note"])
    for i in adj.index:
        for f in FIELDS:
            final.at[i, f"final_{f}"] = adj.at[i, f"final_{f}"]
    final["adjudicated"] = final.index.isin(adj.index)
    final["adjudication_note"] = adj["adjudication_note"].reindex(final.index).fillna("")
    unresolved = disagreements(a1, a2)
    missing = sorted(set(unresolved.ann_id) - set(adj.index)) if len(unresolved) else []
    if missing:
        raise ValueError(f"disagreements without adjudication: {missing[:10]}")
    return final


def write_disagreements(work: Path, pass1: str = "ai_annotator_1.csv", pass2: str = "ai_annotator_2.csv") -> int:
    a1, a2 = load(work / pass1), load(work / pass2)
    d = disagreements(a1, a2)
    d.to_csv(work / "disagreements.csv", index=False, encoding="utf-8-sig")
    return len(d)


HUMAN_LABEL_SOURCE = ("HUMAN annotation: two independent blind annotators ({names}) + adjudication ({date}). "
                      "Annotators did not see each other's labels or any model output.")


def run(work: Path, key_csv: Path, labels_out: Path, json_out: Path, date: str, sample_name: str,
        pass1: str = "ai_annotator_1.csv", pass2: str = "ai_annotator_2.csv", human_names: str = "") -> dict:
    """human_names non-empty => the passes are HUMAN files and label_source says so (plan v4 §4.5)."""
    a1, a2 = load(work / pass1), load(work / pass2)
    adj_p = work / "adjudication.csv"
    adj = pd.read_csv(adj_p, dtype=str, keep_default_na=False).set_index("ann_id") if adj_p.exists() else None
    key = pd.read_csv(key_csv, dtype=str, keep_default_na=False)
    final = merge(a1, a2, adj)

    k = key.set_index("ann_id")
    out = pd.DataFrame({"ann_id": final.index})
    out = out.join(k[["article_id", "stratum", "canonical_url", "publication_date", "source_section", "headline"]],
                   on="ann_id")
    for f in FIELDS:
        out[f"ai_annotator_1_{f}"] = a1[f].reindex(out.ann_id).values
        out[f"ai_annotator_2_{f}"] = a2[f].reindex(out.ann_id).values
        out[f"final_{f}"] = final[f"final_{f}"].reindex(out.ann_id).values
    for n, a in ((1, a1), (2, a2)):
        out[f"ai_annotator_{n}_sentiment_confidence"] = a["sentiment_confidence"].reindex(out.ann_id).values
    out["adjudicated"] = final["adjudicated"].reindex(out.ann_id).values
    out["adjudication_note"] = final["adjudication_note"].reindex(out.ann_id).values
    out["sample"] = sample_name
    out["label_source"] = (HUMAN_LABEL_SOURCE.format(names=human_names, date=date) if human_names else LABEL_SOURCE.format(date=date))
    for f in FIELDS:
        out[f"human_reviewer_{f}"] = ""
    out["human_reviewer_id"] = ""
    labels_out.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(labels_out, index=False, encoding="utf-8-sig")

    res = {"sample": sample_name, "n": len(final), "n_adjudicated": int(final.adjudicated.sum()),
           "label_source": (HUMAN_LABEL_SOURCE.format(names=human_names, date=date) if human_names else LABEL_SOURCE.format(date=date)),
           "agreement": agreement(a1, a2),
           "classifier_frozen_tags": evaluate_classifier(final, key),
           "classifier_current_tagger": evaluate_classifier(final, key, retag_current=True),
           "final_distributions": {f: final[f"final_{f}"].value_counts().to_dict()
                                   for f in ("relevance", "article_type", "sentiment", "market_wide")}}
    sc = work / "annotation_sample_model_scores.csv"
    if sc.exists():
        res["sentiment"] = evaluate_sentiment(final, pd.read_csv(sc, dtype=str, keep_default_na=False))
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    pd.DataFrame(res["agreement"]).to_csv(json_out.with_name(json_out.stem + "_ai_ai_agreement.csv"), index=False)
    return res
