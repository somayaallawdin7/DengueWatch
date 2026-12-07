import argparse
import hashlib
import time
from datetime import datetime, timezone

import pandas as pd
import requests

from denguewatch.config import SELANGOR_PDF_DIR
from denguewatch.ingest.report_manifest import MANIFEST_CSV, wayback_raw_url

DOWNLOAD_LOG_CSV = SELANGOR_PDF_DIR / "_download_log.csv"
CDX_API_URL = "https://web.archive.org/cdx/search/cdx"
PAUSE_BETWEEN_REQUESTS_SECONDS = 2.0
MAX_ATTEMPTS = 4
TIMEOUT_SECONDS = 60
MIN_REAL_PDF_BYTES = 20_000
HEADERS = {"User-Agent": "DengueWatch-research-downloader/0.1 (academic project)"}


class NotAPdfError(Exception):
    pass


class PermanentDownloadError(Exception):
    pass


def check_is_complete_pdf(content, content_type):
    if not content.startswith(b"%PDF"):
        raise NotAPdfError(f"got {content_type} instead of a PDF")
    if b"%%EOF" not in content[-1024:]:
        raise NotAPdfError(f"truncated PDF ({len(content):,} bytes, no %%EOF)")


def fetch_pdf(session, url):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = session.get(url, headers=HEADERS, timeout=TIMEOUT_SECONDS)
            if response.status_code == 404:
                raise PermanentDownloadError("HTTP 404 Not Found")
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(f"temporary HTTP {response.status_code}")
            response.raise_for_status()
            check_is_complete_pdf(response.content, response.headers.get("content-type"))
            return response.content
        except requests.RequestException as error:
            if attempt == MAX_ATTEMPTS:
                raise
            wait_seconds = 5 * 2 ** (attempt - 1)
            print(f"    attempt {attempt} failed ({error}); retrying in {wait_seconds}s")
            time.sleep(wait_seconds)


def other_wayback_captures(session, download_url):
    original_url = download_url.split("id_/", 1)[1]
    response = session.get(CDX_API_URL, headers=HEADERS, timeout=TIMEOUT_SECONDS, params={
        "url": original_url, "fl": "timestamp,length", "filter": "statuscode:200"})
    response.raise_for_status()

    captures = []
    for line in response.text.splitlines():
        timestamp, length = line.split()
        if length.isdigit() and int(length) >= MIN_REAL_PDF_BYTES:
            captures.append((int(length), timestamp))

    urls = [wayback_raw_url(timestamp, original_url) for length, timestamp in sorted(captures, reverse=True)]
    return [url for url in urls if url != download_url]


def fetch_with_fallback(session, entry):
    try:
        return fetch_pdf(session, entry.download_url), entry.download_url
    except NotAPdfError:
        if entry.source != "wayback":
            raise
        for url in other_wayback_captures(session, entry.download_url):
            time.sleep(PAUSE_BETWEEN_REQUESTS_SECONDS)
            try:
                return fetch_pdf(session, url), url
            except (NotAPdfError, requests.RequestException):
                continue
        raise NotAPdfError("no archived capture of this file is a real PDF")


def save_atomically(content, target):
    partial_file = target.with_suffix(target.suffix + ".part")
    partial_file.write_bytes(content)
    partial_file.rename(target)


def download_all(manifest, output_dir, limit=None):
    output_dir.mkdir(parents=True, exist_ok=True)
    entries = manifest if limit is None else manifest.head(limit)
    log_rows = []

    with requests.Session() as session:
        for position, entry in enumerate(entries.itertuples(), 1):
            target = output_dir / entry.local_name
            status, error_message, used_url = "skipped_exists", "", entry.download_url
            if not target.exists():
                try:
                    content, used_url = fetch_with_fallback(session, entry)
                    save_atomically(content, target)
                    status = "downloaded"
                except Exception as error:
                    status, error_message = "failed", str(error)[:200]
                time.sleep(PAUSE_BETWEEN_REQUESTS_SECONDS)
            print(f"[{position:3d}/{len(entries)}] {status:15s} {entry.local_name} {error_message}")

            content = target.read_bytes() if target.exists() else b""
            log_rows.append({
                "local_name": entry.local_name,
                "source": entry.source,
                "download_url": used_url,
                "status": status,
                "error": error_message,
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest() if content else "",
                "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            })
    return pd.DataFrame(log_rows)


def main():
    parser = argparse.ArgumentParser(description="Download the weekly report PDFs listed in the manifest.")
    parser.add_argument("--limit", type=int, default=None, help="only the first N files")
    parser.add_argument("--source", choices=["site", "wayback"], default=None)
    args = parser.parse_args()

    manifest = pd.read_csv(MANIFEST_CSV, dtype={"wayback_timestamp": str})
    if args.source:
        manifest = manifest[manifest["source"] == args.source]
    download_log = download_all(manifest, SELANGOR_PDF_DIR, args.limit)
    download_log.to_csv(DOWNLOAD_LOG_CSV, index=False)

    print("\nSummary:", download_log["status"].value_counts().to_dict())
    failed = download_log[download_log["status"] == "failed"]
    if not failed.empty:
        print("Failed files (re-run to retry only these):")
        print(failed[["local_name", "error"]].to_string(index=False))


if __name__ == "__main__":
    main()
