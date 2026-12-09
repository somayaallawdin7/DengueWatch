from types import SimpleNamespace

import pytest
import requests

from denguewatch.ingest import download_reports
from denguewatch.ingest.download_reports import NotAPdfError, PermanentDownloadError, fetch_pdf

VALID_PDF = b"%PDF-1.7 fake\n%%EOF\n"


class FakeResponse:
    def __init__(self, status=200, content=VALID_PDF, content_type="application/pdf", text=""):
        self.status_code = status
        self.content = content
        self.text = text
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    def get(self, *args, **kwargs):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(download_reports.time, "sleep", lambda seconds: None)


def test_returns_pdf_bytes():
    assert fetch_pdf(FakeSession([FakeResponse()]), "url").startswith(b"%PDF")


def test_retries_after_connection_cut_mid_download():
    session = FakeSession([requests.exceptions.ChunkedEncodingError("IncompleteRead"), FakeResponse()])
    assert fetch_pdf(session, "url").startswith(b"%PDF")
    assert session.calls == 2


def test_retries_on_503():
    session = FakeSession([FakeResponse(503), FakeResponse(503), FakeResponse()])
    fetch_pdf(session, "url")
    assert session.calls == 3


def test_404_is_not_retried():
    session = FakeSession([FakeResponse(404)])
    with pytest.raises(PermanentDownloadError):
        fetch_pdf(session, "url")
    assert session.calls == 1


def test_html_page_is_rejected_without_retry():
    session = FakeSession([FakeResponse(content=b"<!doctype html>Please wait while your request is being verified")])
    with pytest.raises(NotAPdfError):
        fetch_pdf(session, "url")
    assert session.calls == 1


def test_truncated_pdf_is_rejected():
    session = FakeSession([FakeResponse(content=b"%PDF-1.5\n" + b"0" * 2000)])
    with pytest.raises(NotAPdfError, match="truncated"):
        fetch_pdf(session, "url")


ORIGINAL_URL = "https://jknselangor.moh.gov.my/images/2023/denggi/ME10_23.pdf"
ARCHIVE_ENTRY = SimpleNamespace(
    source="wayback",
    download_url=f"https://web.archive.org/web/20230322095715id_/{ORIGINAL_URL}",
)
BOT_CHECK_PAGE = FakeResponse(content=b"<!doctype html>Please wait...")


def test_falls_back_to_biggest_capture():
    wayback_listing = FakeResponse(text="20230322095715 1235\n20230402140120 745\n"
                                    "20230515194140 488024\n20230929104013 1240")
    session = FakeSession([BOT_CHECK_PAGE, wayback_listing, FakeResponse()])
    content, used_url = download_reports.fetch_with_fallback(session, ARCHIVE_ENTRY)
    assert content.startswith(b"%PDF")
    assert "20230515194140id_" in used_url
    assert session.calls == 3


def test_gives_up_when_no_capture_is_big_enough():
    session = FakeSession([BOT_CHECK_PAGE, FakeResponse(text="20230322095715 1235")])
    with pytest.raises(NotAPdfError):
        download_reports.fetch_with_fallback(session, ARCHIVE_ENTRY)
