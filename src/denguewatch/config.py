from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"

SELANGOR_PDF_DIR = RAW_DIR / "selangor_pdfs"

SELANGOR_DISTRICTS = [
    "Petaling",
    "Hulu Langat",
    "Gombak",
    "Klang",
    "Sepang",
    "Kuala Langat",
    "Hulu Selangor",
    "Kuala Selangor",
    "Sabak Bernam",
]
