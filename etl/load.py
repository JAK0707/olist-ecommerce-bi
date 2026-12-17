"""LOAD: create the warehouse schema and bulk-load tables with PostgreSQL COPY."""
import csv
import io
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, text

# Parents first so foreign keys are satisfied
LOAD_ORDER = ["dim_date", "dim_customer", "dim_seller", "dim_product",
              "fact_orders", "fact_order_items"]


def run_sql_file(engine: Engine, path: Path) -> None:
    sql = Path(path).read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)
    print(f"  ran {Path(path).name}")


def _copy_method(table, conn, keys, data_iter):
    """pandas.to_sql 'method' hook that streams rows through COPY (much faster than INSERT)."""
    buf = io.StringIO()
    csv.writer(buf).writerows(data_iter)
    buf.seek(0)
    cols = ", ".join(f'"{k}"' for k in keys)
    name = f"{table.schema}.{table.name}" if table.schema else table.name
    with conn.connection.cursor() as cur:
        cur.copy_expert(f"COPY {name} ({cols}) FROM STDIN WITH (FORMAT csv)", buf)


def load(engine: Engine, tables: dict[str, pd.DataFrame], schema: str = "dw") -> None:
    for name in LOAD_ORDER:
        df = tables[name]
        df.to_sql(name, engine, schema=schema, if_exists="append", index=False,
                  method=_copy_method, chunksize=50_000)
        print(f"  loaded {schema}.{name:<18} {len(df):>9,} rows")

    # Reconcile: row counts in the database must match what we built
    with engine.connect() as conn:
        for name in LOAD_ORDER:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {schema}.{name}")).scalar_one()
            if n != len(tables[name]):
                raise RuntimeError(f"Row count mismatch for {name}: db={n} df={len(tables[name])}")
    print("  row-count reconciliation passed")
