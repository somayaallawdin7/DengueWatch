import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

import pandas as pd

from denguewatch.config import DATA_DIR

SITE_BASE = "https://jknselangor.moh.gov.my"
MANIFEST_DIR = DATA_DIR / "manifests"
SITE_LINKS_FILE = MANIFEST_DIR / "site_links_2026.txt"
WAYBACK_CDX_FILE = MANIFEST_DIR / "wayback_cdx_2021_2025.txt"
MANIFEST_CSV = MANIFEST_DIR / "selangor_pdf_manifest.csv"

_WEEKLY_REPORT = re.compile(r"/ME\d", re.IGNORECASE)
_YEAR_IN_PATH = re.compile(r"/images/(\d{4})/")


@dataclass(frozen=True)
class ManifestRow:
    path: str
    year: int
    source: str
    download_url: str
    wayback_ts: str | None
    local_name: str


def normalise_path(url):
    path = urlparse(url).path if "://" in url else url
    return path.replace("%2520", "%20")


def local_name_for(path, year):
    name = unquote(Path(path).name).replace(" ", "_")
    return f"{year}__{name}"


def wayback_raw_url(ts, original):
    return f"https://web.archive.org/web/{ts}id_/{original}"


def rows_from_site(lines):
    rows = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or not _WEEKLY_REPORT.search(line):
            continue
        path = normalise_path(line)
        year = int(_YEAR_IN_PATH.search(path).group(1))
        rows.append(ManifestRow(path, year, "site", SITE_BASE + path, None,
                                local_name_for(path, year)))
    return rows


def rows_from_wayback(lines):
    rows = []
    for line in lines:
        parts = line.split()
        if len(parts) < 2 or not _WEEKLY_REPORT.search(parts[1]):
            continue
        ts, original = parts[0], parts[1]
        path = normalise_path(original)
        match = _YEAR_IN_PATH.search(path)
        if not match:
            continue
        year = int(match.group(1))
        rows.append(ManifestRow(path, year, "wayback", wayback_raw_url(ts, original), ts,
                                local_name_for(path, year)))
    return rows


def build_manifest(site_lines, wayback_lines):
    df = pd.DataFrame([r.__dict__ for r in rows_from_site(site_lines) + rows_from_wayback(wayback_lines)])
    df["_priority"] = (df["source"] == "site").astype(int)
    df = (df.sort_values(["path", "_priority", "wayback_ts"], ascending=[True, False, False],
                         na_position="first")
            .drop_duplicates("path", keep="first")
            .drop(columns="_priority"))

    clashes = df[df.duplicated("local_name", keep=False)]
    if not clashes.empty:
        raise ValueError(f"Local file name clash:\n{clashes[['path', 'local_name']]}")

    return df.sort_values(["year", "local_name"]).reset_index(drop=True)


def main():
    site = SITE_LINKS_FILE.read_text().splitlines()
    wayback = WAYBACK_CDX_FILE.read_text().splitlines()
    df = build_manifest(site, wayback)
    df.to_csv(MANIFEST_CSV, index=False)
    print(f"Wrote {len(df)} files to {MANIFEST_CSV.relative_to(DATA_DIR.parent)}")
    print(df.groupby(["year", "source"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
