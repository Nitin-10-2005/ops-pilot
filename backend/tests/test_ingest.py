import duckdb
import pytest

from jobs.ingest import store_sales, write_history


def test_m5_shape_selection_and_missing_prices(tmp_path) -> None:
    sales_file = tmp_path / "sales.csv"
    sales_file.write_text(
        "id,item_id,store_id,dept_id,cat_id,state_id,d_1,d_2\n"
        "z,Z,CA_1,D,C,CA,5,6\n"
        "a,A,CA_1,D,C,CA,0,3\n"
        "other,A,TX_1,D,C,TX,500,200\n"
    )
    (tmp_path / "calendar.csv").write_text(
        "d,date,wm_yr_wk,event_name_1,event_name_2\n"
        "d_1,2020-01-01,101,,\n"
        "d_2,2020-01-02,102,,\n"
    )
    prices = tmp_path / "sell_prices.csv"
    prices.write_text("store_id,item_id,wm_yr_wk,sell_price\nCA_1,A,102,3.99\n")
    sales = store_sales(sales_file, "CA_1", 1)
    output = tmp_path / "snapshot.parquet"
    stats = write_history(sales, tmp_path, output)
    with duckdb.connect() as connection:
        rows = connection.execute(
            "SELECT series_id, units, sell_price FROM read_parquet(?) ORDER BY date",
            [str(output)],
        ).fetchall()
    assert (stats["row_count"], stats["series_count"]) == (2, 1)
    assert rows == [("a", 0, None), ("a", 3, 3.99)]
    with prices.open("a") as file:
        file.write("CA_1,A,102,2.99\n")
    with pytest.raises(ValueError, match="duplicate"):
        write_history(sales, tmp_path, output)
