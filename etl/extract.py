"""EXTRACT: read the 9 raw Olist CSVs into DataFrames."""
from pathlib import Path

import pandas as pd

from config import RAW_FILES

# Zip prefixes lose leading zeros if read as numbers, so read them as text
_STR_COLS = {
    "customer_zip_code_prefix": str,
    "seller_zip_code_prefix": str,
    "geolocation_zip_code_prefix": str,
}


def extract(raw_dir: Path) -> dict[str, pd.DataFrame]:
    raw_dir = Path(raw_dir)
    missing = [f for f in RAW_FILES.values() if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing files in {raw_dir}:\n  " + "\n  ".join(missing)
            + "\nDownload the dataset from Kaggle (see README) and unzip it there."
        )

    frames = {}
    for name, fname in RAW_FILES.items():
        # utf-8-sig strips the BOM some versions of the translation file carry
        df = pd.read_csv(raw_dir / fname, encoding="utf-8-sig", dtype=_STR_COLS)
        frames[name] = df
        print(f"  extracted {name:<22} {len(df):>9,} rows  {df.shape[1]:>2} cols")
    return frames
