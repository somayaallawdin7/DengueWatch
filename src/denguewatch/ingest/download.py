import argparse
import hashlib
import time
from datetime import datetime, timezone

import pandas as pd
import requests

from denguewatch.config import SELANGOR_PDF_DIR
from denguewatch.ingest.manifest import MANIFEST_CSV, wayback_raw_url

DOWNLOAD_LOG = SELANGOR_PDF_DIR / "_download_log.csv"
PAUSE_SECONDS = 2.0
MAX_ATTEMPTS = 4
TIMEOUT_SECONDS = 60
HEADERS = {"User-Agent": "DengueWatch-research-downloader/0.1 (academic project)"}


class NotAPdfError(Exception):
    pass


class PermanentError(Exception):
    pass


def fetch_pdf(session, url):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = session.get(url, headers=HEADERS, timeout=TIMEOUT_SECONDS)
            if resp.status_code == 404:
                raise PermanentError("HTTP 404 Not Found")
            if resp.status_code == 429 or resp.status_code >= 500:
                raise requests.HTTPError(f"temporary HTTP {resp.status_code}")
            resp.raise_for_status()
            if not resp.content.startswith(b"%PDF"):
                raise NotAPdfError(f"got {resp.headers.get('content-type')} instead of a PDF")
            if b"%%EOF" not in resp.content[-1024:]:
                raise NotAPdfError(f"truncated PDF ({len(resp.content):,} bytes, no %%EOF)")
            return resp.content
        except requests.RequestException as err:
            if attempt == MAX_ATTEMPTS:
                raise
            wait = 5 * 2 ** (attempt - 1)
            print(f"    attempt {attempt} failed ({err}); retrying in {wait}s")
            time.sleep(wait)


CDX_API = "https://web.archive.org/cdx/search/cdx"
MIN_REAL_PDF_BYTES = 20_000


def wayback_alternatives(session, download_url):
    original = download_url.split("id_/", 1)[1]
    resp = session.get(CDX_API, headers=HEADERS, timeout=TIMEOUT_SECONDS, params={
        "url": original, "fl": "timestamp,length", "filter": "statuscode:200"})
    resp.raise_for_status()
    captures = []
    for line in resp.text.splitlines():
        ts, length = line.split()
        if length.isdigit() and int(length) >= MIN_REAL_PDF_BYTES:
            captures.append((int(length), ts))
    return [wayback_raw_url(ts, original) for _, ts in sorted(captures, reverse=True)
            if wayback_raw_url(ts, original) != download_url]


def fetch_with_fallback(session, row):
    try:
        return fetch_pdf(session, row.download_url), row.download_url
    except NotAPdfError:
        if row.source != "wayback":
            raise
        for url in wayback_alternatives(session, row.download_url):
            time.sleep(PAUSE_SECONDS)
            try:
                return fetch_pdf(session, url), url
            except (NotAPdfError, requests.RequestException):
                continue
        raise NotAPdfError("no archived capture of this file is a real PDF")


def save_atomically(data, target):
    tmp = target.with_suffix(target.suffix + ".part")
    tmp.write_bytes(data)
    tmp.rename(target)


def download_all(manifest, out_dir, limit=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = manifest if limit is None else manifest.head(limit)
    log = []
    with requests.Session() as session:
        for i, row in enumerate(rows.itertuples(), 1):
            target = out_dir / row.local_name
            status, error, used_url = "skipped_exists", "", row.download_url
            if not target.exists():
                try:
                    data, used_url = fetch_with_fallback(session, row)
                    save_atomically(data, target)
                    status = "downloaded"
                except Exception as err:
                    status, error = "failed", str(err)[:200]
                time.sleep(PAUSE_SECONDS)
            print(f"[{i:3d}/{len(rows)}] {status:15s} {row.local_name} {error}")

            data = target.read_bytes() if target.exists() else b""
            log.append({
                "local_name": row.local_name,
                "source": row.source,
                "download_url": used_url,
                "status": status,
                "error": error,
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest() if data else "",
                "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            })
    return pd.DataFrame(log)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=None, help="only the first N files (for testing)")
    parser.add_argument("--source", choices=["site", "wayback"], default=None,
                        help="only files from this source (default: both)")
    args = parser.parse_args()

    manifest = pd.read_csv(MANIFEST_CSV, dtype={"wayback_ts": str})
    if args.source:
        manifest = manifest[manifest["source"] == args.source]
    log = download_all(manifest, SELANGOR_PDF_DIR, args.limit)
    log.to_csv(DOWNLOAD_LOG, index=False)

    print("\nSummary:", log["status"].value_counts().to_dict())
    failed = log[log["status"] == "failed"]
    if not failed.empty:
        print("Failed files (re-run the script later to retry only these):")
        print(failed[["local_name", "error"]].to_string(index=False))


if __name__ == "__main__":
    main()
