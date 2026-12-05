import pytest
import requests

from denguewatch.ingest import download
from denguewatch.ingest.download import NotAPdfError, PermanentError, fetch_pdf


class FakeResponse:
    def __init__(self, status=200, content=b"%PDF-1.7 fake\n%%EOF\n", content_type="application/pdf"):
        self.status_code = status
        self.content = content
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
    monkeypatch.setattr(download.time, "sleep", lambda s: None)


def test_returns_pdf_bytes():
    assert fetch_pdf(FakeSession([FakeResponse()]), "u").startswith(b"%PDF")


def test_retries_after_connection_cut_mid_download():
    session = FakeSession([requests.exceptions.ChunkedEncodingError("IncompleteRead"), FakeResponse()])
    assert fetch_pdf(session, "u").startswith(b"%PDF")
    assert session.calls == 2


def test_retries_on_503_then_succeeds():
    session = FakeSession([FakeResponse(503), FakeResponse(503), FakeResponse()])
    fetch_pdf(session, "u")
    assert session.calls == 3


def test_404_is_not_retried():
    session = FakeSession([FakeResponse(404)])
    with pytest.raises(PermanentError):
        fetch_pdf(session, "u")
    assert session.calls == 1


def test_html_page_is_rejected_without_retry():
    html = FakeResponse(200, b"<!doctype html>Please wait while your request is being verified")
    session = FakeSession([html])
    with pytest.raises(NotAPdfError):
        fetch_pdf(session, "u")
    assert session.calls == 1


def test_truncated_pdf_is_rejected():
    cut = FakeResponse(200, b"%PDF-1.5\n" + b"0" * 2000)
    with pytest.raises(NotAPdfError, match="truncated"):
        fetch_pdf(FakeSession([cut]), "u")


ORIGINAL = "https://jknselangor.moh.gov.my/images/2023/denggi/ME10_23.pdf"
BAD_URL = f"https://web.archive.org/web/20230322095715id_/{ORIGINAL}"


class Row:
    source = "wayback"
    download_url = BAD_URL


def cdx_response(text):
    r = FakeResponse(200, b"")
    r.text = text
    return r


def test_falls_back_to_biggest_real_capture():
    cdx = ("20230322095715 1235\n20230402140120 745\n"
           "20230515194140 488024\n20230929104013 1240")
    bot_page = FakeResponse(200, b"<!doctype html>Please wait...")
    session = FakeSession([bot_page, cdx_response(cdx), FakeResponse()])
    data, used = download.fetch_with_fallback(session, Row())
    assert data.startswith(b"%PDF")
    assert "20230515194140id_" in used
    assert session.calls == 3


def test_gives_up_when_no_capture_is_big_enough():
    bot_page = FakeResponse(200, b"<!doctype html>Please wait...")
    session = FakeSession([bot_page, cdx_response("20230322095715 1235")])
    with pytest.raises(NotAPdfError):
        download.fetch_with_fallback(session, Row())
