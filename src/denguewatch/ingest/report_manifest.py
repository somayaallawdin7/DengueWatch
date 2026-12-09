import re
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

import pandas as pd

from denguewatch.config import DATA_DIR

SITE_BASE_URL = "https://jknselangor.moh.gov.my"
MANIFEST_DIR = DATA_DIR / "manifests"
SITE_LINKS_FILE = MANIFEST_DIR / "site_links_2026.txt"
WAYBACK_CDX_FILE = MANIFEST_DIR / "wayback_cdx_2021_2025.txt"
MANIFEST_CSV = MANIFEST_DIR / "selangor_pdf_manifest.csv"

WEEKLY_REPORT_PATTERN = re.compile(r"/ME\d", re.IGNORECASE)
YEAR_FOLDER_PATTERN = re.compile(r"/images/(\d{4})/")


@dataclass(frozen=True)
class ManifestEntry:
    path: str
    year: int
    source: str
    download_url: str
    wayback_timestamp: str | None
    local_name: str


def normalise_path(url):
    path = urlparse(url).path if "://" in url else url
    return path.replace("%2520", "%20")


def local_name_for(path, year):
    file_name = unquote(Path(path).name).replace(" ", "_")
    return f"{year}__{file_name}"


def wayback_raw_url(timestamp, original_url):
    return f"https://web.archive.org/web/{timestamp}id_/{original_url}"


def entries_from_site(lines):
    entries = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or not WEEKLY_REPORT_PATTERN.search(line):
            continue
        path = normalise_path(line)
        year = int(YEAR_FOLDER_PATTERN.search(path).group(1))
        entries.append(ManifestEntry(path, year, "site", SITE_BASE_URL + path, None,
                                     local_name_for(path, year)))
    return entries


def entries_from_wayback(wayback_lines):
    entries = []
    for line in wayback_lines:
        fields = line.split()
        if len(fields) < 2 or not WEEKLY_REPORT_PATTERN.search(fields[1]):
            continue
        timestamp, original_url = fields[0], fields[1]
        path = normalise_path(original_url)
        year_match = YEAR_FOLDER_PATTERN.search(path)
        if not year_match:
            continue
        year = int(year_match.group(1))
        entries.append(ManifestEntry(path, year, "wayback", wayback_raw_url(timestamp, original_url),
                                     timestamp, local_name_for(path, year)))
    return entries


def build_manifest(site_lines, wayback_lines):
    entries = entries_from_site(site_lines) + entries_from_wayback(wayback_lines)
    manifest = pd.DataFrame([asdict(entry) for entry in entries])
    manifest["from_site"] = manifest["source"] == "site"
    manifest = (manifest
                .sort_values(["path", "from_site", "wayback_timestamp"],
                             ascending=[True, False, False], na_position="first")
                .drop_duplicates("path")
                .drop(columns="from_site"))

    clashes = manifest[manifest.duplicated("local_name", keep=False)]
    if not clashes.empty:
        raise ValueError(f"two paths map to the same local file:\n{clashes[['path', 'local_name']]}")

    return manifest.sort_values(["year", "local_name"]).reset_index(drop=True)


def main():
    manifest = build_manifest(SITE_LINKS_FILE.read_text().splitlines(),
                              WAYBACK_CDX_FILE.read_text().splitlines())
    manifest.to_csv(MANIFEST_CSV, index=False)
    print(f"{len(manifest)} files -> {MANIFEST_CSV.relative_to(DATA_DIR.parent)}")
    print(manifest.groupby(["year", "source"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
