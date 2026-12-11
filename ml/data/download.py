"""Download the Microsoft Hospital Length of Stay dataset (MIT License) into ml/data/.

Dataset: Microsoft Machine Learning Server — Hospital Length of Stay (100,000 inpatient encounters)
Repository: https://github.com/microsoft/r-server-hospital-length-of-stay
License: MIT

    uv run --project backend python -m ml.data.download
"""
import gzip
import shutil
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/microsoft/r-server-hospital-length-of-stay/master/Data/LengthOfStay.csv"
DATA_DIR = Path(__file__).resolve().parent
RAW = DATA_DIR / "raw"
PACKAGED = DATA_DIR / "datasets" / "microsoft_hospital_los.csv.gz"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    PACKAGED.parent.mkdir(parents=True, exist_ok=True)
    target = RAW / "LengthOfStay.csv"
    if not target.exists():
        print(f"Downloading {URL} ...")
        with urllib.request.urlopen(URL, timeout=120) as resp:
            target.write_bytes(resp.read())
        print(f"Saved raw CSV to {target}")
    else:
        print(f"Already present: {target}")
    with target.open("rb") as f_in, gzip.open(PACKAGED, "wb", compresslevel=9) as f_out:
        shutil.copyfileobj(f_in, f_out)
    print(f"Packaged gzipped dataset at {PACKAGED} ({PACKAGED.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
