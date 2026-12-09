import json
import re
import sys
import time
from datetime import date

import pandas as pd
import requests
from bs4 import BeautifulSoup

from denguewatch.config import PROCESSED_DIR, RAW_DIR

IDENGUE_RAW_DIR = RAW_DIR / "idengue"
OUTBREAKS_DIR = PROCESSED_DIR / "idengue_outbreaks"
GEOCODE_CACHE = IDENGUE_RAW_DIR / "geocode_cache.json"

HOTSPOTS_URL = "https://idengue.mysa.gov.my/hotspotutama.php"
OUTBREAKS_URL = "https://idengue.mysa.gov.my/kluster.php"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "DengueWatch-research-downloader/0.1 (academic project)"}

SHORT_FORMS = {"TMN": "TAMAN", "APPT": "APARTMENT", "APT": "APARTMENT", "KG": "KAMPUNG",
               "BDR": "BANDAR", "JLN": "JALAN", "SG": "SUNGAI", "PST": "PUSAT"}
COMMON_WORDS = {"JALAN", "TAMAN", "KAMPUNG", "BANDAR", "APARTMENT", "FLAT", "SRI", "SERI", "BARU",
                "INDAH", "RUMAH", "KEDAI", "PANGSAPURI", "KONDO", "COURT", "PERDANA", "UTAMA", "JAYA"}
PARTS_TO_REMOVE = [r"^E\d+\.\s*", r"\(.*?\)", r"\[.*?\]", r"\bBLOK\b.*$", r"\bFASA\s+\w+", r"\bZON\s+\w+",
                   r"\bLOT\s+\d+", r"\bSEKSYEN\s+\d+\b", r"\b\d+\b", r","]


def download_pages(folder):
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "hotspots.html").exists():
        response = requests.get(HOTSPOTS_URL, headers=HEADERS, timeout=60)
        response.raise_for_status()
        (folder / "hotspots.html").write_bytes(response.content)
        time.sleep(2)
    if not (folder / "outbreaks_selangor.html").exists():
        form = {"negeri": "SELANGOR", "preview_button": "Papar"}
        response = requests.post(OUTBREAKS_URL, data=form, headers=HEADERS, timeout=60)
        response.raise_for_status()
        (folder / "outbreaks_selangor.html").write_bytes(response.content)


def read_table(html):
    page = BeautifulSoup(html, "html.parser")
    table = page.find("th", string=re.compile(r"^\s*NO\s*$")).find_parent("table")
    rows = []
    for row in table.find_all("tr"):
        cells = [cell.get_text(" ", strip=True) for cell in row.find_all("td")]
        if cells:
            rows.append(cells)
    return rows


def report_week(html):
    match = re.search(r"ME:\s*(\d+)", html)
    if match:
        return int(match.group(1))


def parse_hotspots(html):
    rows = [row[2:6] for row in read_table(html) if row[1] == "SELANGOR"]
    hotspots = pd.DataFrame(rows, columns=["locality", "cumulative_cases", "outbreak_start", "outbreak_days"])
    hotspots["cumulative_cases"] = hotspots["cumulative_cases"].astype(int)
    hotspots["outbreak_days"] = hotspots["outbreak_days"].astype(int)
    hotspots["outbreak_start"] = pd.to_datetime(hotspots["outbreak_start"], format="%d-%m-%Y")
    hotspots["outbreak_number"] = range(1, len(hotspots) + 1)
    hotspots["kind"] = "hotspot"
    return hotspots


def split_localities(text):
    localities = []
    for piece in text.split(","):
        piece = piece.strip()
        if not piece:
            continue
        words = re.findall(r"[A-Z]{2,}", piece.upper())
        if len(words) == 1:
            new_place = SHORT_FORMS.get(words[0], words[0]) in COMMON_WORDS
        else:
            new_place = len(words) >= 2
        if localities and not new_place:
            localities[-1] += ", " + piece
        else:
            localities.append(piece)
    return localities


def parse_outbreaks(html):
    rows = []
    for number, text in read_table(html):
        for locality in split_localities(text):
            rows.append({"outbreak_number": int(number), "locality": locality})
    outbreaks = pd.DataFrame(rows)
    outbreaks["kind"] = "outbreak"
    return outbreaks


def clean_locality(name):
    name = name.upper()
    for pattern in PARTS_TO_REMOVE:
        name = re.sub(pattern, " ", name)
    words = []
    for word in name.split():
        word = word.strip(".,&:-/'()[]")
        if len(re.sub(r"[^A-Z]", "", word)) >= 2:
            words.append(SHORT_FORMS.get(word, word))
    return " ".join(words)


def search_names(name):
    words = clean_locality(name).split()
    if len(words) < 2:
        return []
    names = [" ".join(words)]
    for size in [3, 2]:
        shorter = " ".join(words[-size:])
        only_common_words = all(word in COMMON_WORDS for word in words[-size:])
        if len(words) > size and shorter not in names and not only_common_words:
            names.append(shorter)
    return names


def geocode(name, cache, session):
    names = search_names(name)
    for query in names:
        if query not in cache:
            params = {"q": query + ", Selangor", "format": "jsonv2", "countrycodes": "my", "limit": 1,
                      "viewbox": "100.8,3.9,102.0,2.5", "bounded": 1}
            response = session.get(NOMINATIM_URL, params=params, headers=HEADERS, timeout=60)
            response.raise_for_status()
            results = response.json()
            cache[query] = None
            if results:
                cache[query] = {"latitude": float(results[0]["lat"]), "longitude": float(results[0]["lon"])}
            time.sleep(1.1)
        if cache[query]:
            location = dict(cache[query])
            location["matched_name"] = query
            location["exact_match"] = query == names[0]
            return location
    return {"latitude": None, "longitude": None, "matched_name": None, "exact_match": False}


def add_locations(table):
    cache = json.loads(GEOCODE_CACHE.read_text()) if GEOCODE_CACHE.exists() else {}
    session = requests.Session()
    locations = []
    for number, name in enumerate(table["locality"], start=1):
        locations.append(geocode(name, cache, session))
        if number % 50 == 0:
            print(number, "of", len(table))
            GEOCODE_CACHE.write_text(json.dumps(cache, indent=1))
    GEOCODE_CACHE.write_text(json.dumps(cache, indent=1))
    return pd.concat([table.reset_index(drop=True), pd.DataFrame(locations)], axis=1)


def main():
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    folder = IDENGUE_RAW_DIR / day.isoformat()
    download_pages(folder)

    hotspots_html = (folder / "hotspots.html").read_text(errors="replace")
    outbreaks_html = (folder / "outbreaks_selangor.html").read_text(errors="replace")
    table = pd.concat([parse_hotspots(hotspots_html), parse_outbreaks(outbreaks_html)], ignore_index=True)
    table = add_locations(table)
    table["snapshot_date"] = pd.Timestamp(day)
    table["report_week"] = report_week(hotspots_html)

    OUTBREAKS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_parquet(OUTBREAKS_DIR / f"{day}.parquet", index=False)
    print(table.groupby("kind")[["locality", "latitude"]].count())


if __name__ == "__main__":
    main()
