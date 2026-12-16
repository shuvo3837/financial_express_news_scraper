# audit_other_sections.py   → python audit_other_sections.py
import pandas as pd

df = pd.read_csv("data/interim/cdx_inventory_2012_2026.csv", dtype=str).fillna("")
df["canon"] = (df["original"].str.replace(":80", "", regex=False)
                             .str.replace("http://", "https://", regex=False))
df = df.drop_duplicates("canon")
other = df[~df["canon"].str.contains("/print/", regex=False)].copy()
other["path"] = other["canon"].str.replace(r"^https://[^/]+", "", regex=True)
other["shape"] = (other["path"].str.replace(r"\d+", "N", regex=True)
                               .str.replace(r"[a-z\-]{12,}", "SLUG", regex=True))

print("non-print URLs:", len(other))
print("\nTop URL shapes:\n", other["shape"].value_counts().head(25).to_string())

for sec in ["stock-corporate", "trade-market", "detailed-dse-trading", "first-page"]:
    s = other[other["section"] == sec]
    print(f"\n== {sec}: {len(s)} URLs ==")
    print(s["canon"].sample(min(8, len(s)), random_state=1).to_string(index=False))