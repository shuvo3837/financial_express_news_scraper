import pandas as pd

PATH = "data/interim/cdx_inventory_2012_2026.csv"

df = pd.read_csv(PATH, dtype=str).fillna("")

df["canon"] = (
    df["original"]
    .str.replace(":80", "", regex=False)
    .str.replace("http://", "https://", regex=False)
)

art = (
    df[df["canon"].str.contains("/print/", regex=False)]
    .drop_duplicates("canon")
    .copy()
)

art["slug"] = art["canon"].str.extract(r"/print/([^/?#]+)")[0]
art["has_epoch"] = art["slug"].str.contains(r"-\d{10}$", na=False)

print("=" * 65)
print("URL GENERATION AUDIT")
print("=" * 65)

print("Unique print URLs:", len(art))
print("With epoch:", art["has_epoch"].sum())
print("Slug-only:", (~art["has_epoch"]).sum())

print("\nCapture year x URL generation:")
print(pd.crosstab(art["capture_year"], art["has_epoch"]).to_string())

epoch_rows = art.loc[art["has_epoch"]].copy()

epoch = epoch_rows["slug"].str.extract(r"-(\d{10})$")[0].astype("int64")

posted = (
    pd.to_datetime(epoch, unit="s", utc=True)
    .dt.tz_convert("Asia/Dhaka")
)

edition = posted + pd.Timedelta(hours=10)

print("\nEpoch URL edition-year distribution:")
print(edition.dt.year.value_counts().sort_index().to_string())

print("\nEarliest edition:", edition.min())
print("Latest edition:", edition.max())

print("\nEpoch URL count by edition year:")
print(edition.dt.year.value_counts().sort_index().to_string())
