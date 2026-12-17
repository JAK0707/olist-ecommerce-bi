"""End-to-end pipeline:  Extract -> Quality report -> Transform -> Load -> Mart views
-> SQL analysis + key findings -> Tableau CSV exports.

Usage
-----
    python run_pipeline.py                      # uses RAW_DATA_DIR from .env (default data/raw)
    python run_pipeline.py --raw-dir data/sample
    python run_pipeline.py --skip-analysis --skip-export
"""
import argparse
import time
from pathlib import Path

from sqlalchemy import create_engine, text

from config import DOCS_DIR, RAW_DIR, SQL_DIR, db_url
from etl.data_quality import run_quality_report
from etl.extract import extract
from etl.load import load, run_sql_file
from etl.transform import transform
from scripts import export_for_tableau, run_analysis


def step(title):
    print(f"\n=== {title} ===")
    return time.perf_counter()


def done(t0):
    print(f"  ({time.perf_counter() - t0:.1f}s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw-dir", type=Path, default=RAW_DIR, help="folder with the 9 Olist CSVs")
    ap.add_argument("--skip-analysis", action="store_true")
    ap.add_argument("--skip-export", action="store_true")
    args = ap.parse_args()

    engine = create_engine(db_url())
    with engine.connect() as conn:  # fail fast if the database is not reachable
        conn.execute(text("SELECT 1"))
    DOCS_DIR.mkdir(exist_ok=True)

    t_all = time.perf_counter()

    t = step("1/6 EXTRACT")
    try:
        frames = extract(args.raw_dir)
    except FileNotFoundError as e:
        raise SystemExit(f"\nERROR: {e}")
    done(t)
    t = step("2/6 DATA QUALITY"); run_quality_report(frames, DOCS_DIR); done(t)
    t = step("3/6 TRANSFORM"); tables = transform(frames); done(t)
    t = step("4/6 LOAD (star schema)")
    run_sql_file(engine, SQL_DIR / "01_schema.sql")
    load(engine, tables)
    done(t)
    t = step("5/6 MART VIEWS"); run_sql_file(engine, SQL_DIR / "02_mart_views.sql"); done(t)

    if not args.skip_analysis:
        t = step("6a ANALYSIS"); run_analysis.main(engine); done(t)
    if not args.skip_export:
        t = step("6b TABLEAU EXPORT"); export_for_tableau.main(engine); done(t)

    print(f"\nPipeline finished in {time.perf_counter() - t_all:.1f}s")


if __name__ == "__main__":
    main()
