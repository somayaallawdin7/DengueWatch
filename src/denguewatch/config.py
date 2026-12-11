from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = DATA_DIR / "outputs"
SITES_DIR = PROCESSED_DIR / "construction_sites"

SELANGOR_PDF_DIR = RAW_DIR / "selangor_pdfs"
BOUNDARIES_DIR = RAW_DIR / "boundaries"
MALAYSIA_DISTRICTS_GEOJSON = BOUNDARIES_DIR / "geojson" / "mys_admin2.geojson"
WEATHER_RAW_DIR = RAW_DIR / "weather"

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

MALAYSIA_METRIC_CRS = 3375

SELANGOR_STATE_CODE = "MY17"
DISTRICT_BY_CODE = {
    "MY1701": "Gombak",
    "MY1702": "Hulu Langat",
    "MY1703": "Hulu Selangor",
    "MY1704": "Klang",
    "MY1705": "Kuala Langat",
    "MY1706": "Kuala Selangor",
    "MY1707": "Petaling",
    "MY1708": "Sabak Bernam",
    "MY1709": "Sepang",
}
