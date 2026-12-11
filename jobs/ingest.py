import argparse
import hashlib
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd
from sqlalchemy import insert
from sqlalchemy.dialects.postgresql import insert as pg_insert

from backend.db import data_dir, engine
from backend.models import Dataset, Series
from backend.data_integrity import sha256
from jobs.files import canonical_json
from jobs.profiles import PROFILES, Profile

FILES = ("sales_train_evaluation.csv", "calendar.csv", "sell_prices.csv")
M5_PUBLICATION = {
    "source": "Walmart M5 Forecasting Accuracy",
    "url": "https://doi.org/10.5281/zenodo.10203108",
}
PUBLISHED_MD5 = {
    "sales_train_evaluation.csv": "b806dfc9f30a745102b708c09951f6aa",
    "calendar.csv": "3ffeab2991b0c8e861d008b39ea4c95c",
    "sell_prices.csv": "08c591caa99e55daf3e0ccac913f7c85",
}
DIMENSIONS = ["id", "item_id", "store_id", "dept_id", "cat_id", "state_id"]
MAX_ITEMS = 256


def store_sales(path: Path, store: str, limit: int) -> pd.DataFrame:
    header = pd.read_csv(path, nrows=0).columns
    days = [name for name in header if re.fullmatch(r"d_\d+", name)]
    if not days or days != [f"d_{index}" for index in range(1, len(days) + 1)]:
        raise ValueError("Sales day columns must run consecutively from d_1")
    selected = []
    for chunk in pd.read_csv(
        path, usecols=DIMENSIONS + days, dtype={name: "int32" for name in days}, chunksize=512
    ):
        subset = chunk.loc[chunk["store_id"] == store]
        if not subset.empty:
            selected.append(subset.sort_values("item_id").head(limit))
    if not selected:
        raise ValueError(f"No sales records for store {store}")
    sales = pd.concat(selected, ignore_index=True)
    sales = sales.sort_values("item_id").head(limit)
    if sales[DIMENSIONS].isna().any().any() or sales["id"].duplicated().any():
        raise ValueError("Missing or duplicate series dimensions")
    if sales["item_id"].duplicated().any() or (sales[days] < 0).any().any():
        raise ValueError("Duplicate items or negative observed sales")
    return sales


def write_history(sales: pd.DataFrame, source: Path, output: Path) -> dict:
    calendar_fields = ["d", "date", "wm_yr_wk", "event_name_1", "event_name_2"]
    calendar = pd.read_csv(source / "calendar.csv", usecols=calendar_fields)
    calendar["date"] = pd.to_datetime(calendar["date"], format="%Y-%m-%d")
    days = [column for column in sales.columns if column not in DIMENSIONS]
    if not calendar["d"].is_unique:
        raise ValueError("Calendar contains duplicate day keys")
    dates = calendar.set_index("d").reindex(days)["date"]
    if dates.isna().any() or not dates.diff().iloc[1:].eq(pd.Timedelta(days=1)).all():
        raise ValueError("Calendar must contain consecutive dates for every sales day")
    if calendar.loc[calendar["d"].isin(days), "wm_yr_wk"].isna().any():
        raise ValueError("Missing Walmart week in sales calendar")

    long_sales = sales.melt(id_vars=DIMENSIONS, var_name="d", value_name="units")
    with duckdb.connect(config={"threads": 2, "memory_limit": "1GB"}) as db:
        db.register("sales", long_sales)
        db.register("calendar", calendar)
        db.register("selected", sales[["store_id", "item_id"]])
        db.execute(
            """
            CREATE TEMP TABLE prices AS
            SELECT p.store_id, p.item_id, p.wm_yr_wk, p.sell_price
            FROM read_csv(?, columns={
                'store_id': 'VARCHAR', 'item_id': 'VARCHAR',
                'wm_yr_wk': 'INTEGER', 'sell_price': 'DOUBLE'
            }, header=true) p
            SEMI JOIN selected s USING (store_id, item_id)
            """,
            [str(source / "sell_prices.csv")],
        )
        bad_price = db.execute(
            """
            SELECT 1 FROM prices
            GROUP BY store_id, item_id, wm_yr_wk
            HAVING count(*) > 1 OR count(wm_yr_wk) = 0
                OR bool_or(sell_price IS NULL OR sell_price < 0 OR NOT isfinite(sell_price))
            LIMIT 1
            """
        ).fetchone()
        if bad_price:
            raise ValueError("Invalid or duplicate M5 price rows for selected items")
        db.sql(
            """
            SELECT s.id AS series_id, s.item_id, s.store_id, s.dept_id AS department_id,
                   s.cat_id AS category_id, s.state_id, c.date::DATE AS date,
                   s.units, c.wm_yr_wk, c.event_name_1, c.event_name_2, p.sell_price
            FROM sales s JOIN calendar c USING (d)
            LEFT JOIN prices p ON s.store_id = p.store_id AND s.item_id = p.item_id
                              AND c.wm_yr_wk = p.wm_yr_wk
            ORDER BY series_id, date
            """
        ).write_parquet(str(output), compression="zstd")
    return {
        "series_count": len(sales),
        "row_count": len(long_sales),
        "first_date": dates.iloc[0].date(),
        "last_date": dates.iloc[-1].date(),
    }


def profile_sales(path: Path, profile: Profile) -> pd.DataFrame:
    dimensions = pd.read_csv(path, usecols=DIMENSIONS)
    if dimensions[DIMENSIONS].isna().any().any() or dimensions["id"].duplicated().any():
        raise ValueError("Invalid M5 series keys")
    dimensions["sample_order"] = dimensions["id"].map(lambda value: hashlib.sha256(value.encode()).hexdigest())
    selected = dimensions.sort_values("sample_order").groupby(
        ["store_id", "cat_id"], sort=False
    ).head(profile.per_store_category)
    header = pd.read_csv(path, nrows=0).columns
    days = [name for name in header if re.fullmatch(r"d_\d+", name)]
    if days != [f"d_{index}" for index in range(1, len(days) + 1)] or len(days) < profile.history_days:
        raise ValueError("Incomplete M5 calendar for the requested profile")
    days = days[-profile.history_days:]
    parts = []
    for chunk in pd.read_csv(
        path, usecols=DIMENSIONS + days, dtype=dict.fromkeys(days, "int32"), chunksize=512
    ):
        parts.append(chunk[chunk["id"].isin(selected["id"])])
    sales = pd.concat(parts, ignore_index=True)
    if len(sales) != len(selected) or (sales[days] < 0).any().any():
        raise ValueError("Incomplete or invalid demand series in profile")
    return sales


def ingest(source: Path, store="CA_1", limit=64, profile_name: str | None = None) -> dict:
    if profile_name is None and not 1 <= limit <= MAX_ITEMS:
        raise ValueError(f"items must be between 1 and {MAX_ITEMS}")
    for name, expected in PUBLISHED_MD5.items():
        with (source / name).open("rb") as file:
            published = hashlib.file_digest(file, lambda: hashlib.md5(usedforsecurity=False))
        if published.hexdigest() != expected:
            raise ValueError(f"{name} does not match the published M5 file")
    provenance = {
        **M5_PUBLICATION,
        "format_version": 1,
        "store_id": store,
        "item_limit": limit,
        "selection": "ascending item_id, independent of observed sales",
        "source_sha256": {name: sha256(source / name) for name in FILES},
    }
    if profile_name:
        profile = PROFILES[profile_name]
        store = "M5 multi-store"
        provenance.update(
            format_version=2, profile=profile_name, store_id=store,
            item_limit_per_store_category=profile.per_store_category, history_days=profile.history_days,
            selection="seedless SHA-256 order of series identifiers within each store and category",
            redistribution="restricted",
        )
        del provenance["item_limit"]
    dataset_id = hashlib.sha256(canonical_json(provenance).encode()).hexdigest()
    with engine().connect() as connection:
        existing = connection.execute(
            Dataset.__table__.select().where(Dataset.id == dataset_id)
        ).mappings().one_or_none()
    target = data_dir() / "curated" / f"{dataset_id}.parquet"
    if existing:
        if sha256(target) != existing["manifest"]["parquet_sha256"]:
            raise ValueError("Registered Parquet snapshot failed checksum verification")
        return {**existing, "created": False}

    sales = profile_sales(source / FILES[0], profile) if profile_name else store_sales(source / FILES[0], store, limit)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as staging:
        staged = Path(staging) / "history.parquet"
        stats = write_history(sales, source, staged)
        try:
            target.hardlink_to(staged)
        except FileExistsError:
            if sha256(target) != sha256(staged):
                raise ValueError("Conflicting Parquet snapshot for the same dataset ID") from None

    values = {
        "id": dataset_id,
        "store_id": store,
        **stats,
        "manifest": {**provenance, "parquet_sha256": sha256(target)},
    }
    series = sales[DIMENSIONS].rename(columns={"dept_id": "department_id", "cat_id": "category_id"})
    series = series.assign(dataset_id=dataset_id).to_dict("records")
    with engine().begin() as connection:
        created = connection.execute(
            pg_insert(Dataset).values(values).on_conflict_do_nothing().returning(Dataset.id)
        ).scalar_one_or_none()
        if created:
            connection.execute(insert(Series), series)
    return {**values, "created": bool(created)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a deterministic subset of Walmart M5 sales.")
    parser.add_argument("--source", type=Path, default=data_dir() / "raw")
    parser.add_argument("--store", default="CA_1")
    parser.add_argument("--items", type=int, default=64)
    parser.add_argument("--profile", choices=PROFILES)
    args = parser.parse_args()
    result = ingest(args.source, args.store, args.items, args.profile)
    print(f"{result['id']} {result['row_count']} rows / {result['series_count']} series")


if __name__ == "__main__":
    main()
