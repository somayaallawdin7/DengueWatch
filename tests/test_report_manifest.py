from denguewatch.ingest.report_manifest import build_manifest, local_name_for, normalise_path


def test_normalise_path_ignores_scheme_and_www():
    a = normalise_path("http://www.jknselangor.moh.gov.my:80/images/2022/Denggi/ME40.pdf")
    b = normalise_path("https://jknselangor.moh.gov.my/images/2022/Denggi/ME40.pdf")
    assert a == b == "/images/2022/Denggi/ME40.pdf"


def test_local_name_has_year_and_no_spaces():
    assert local_name_for("/images/2023/denggi/ME46%2023.pdf", 2023) == "2023__ME46_23.pdf"


def test_same_file_twice_in_archive_keeps_newest_capture():
    wayback = [
        "20221130111343 http://www.jknselangor.moh.gov.my/images/2022/Denggi/ME40.pdf",
        "20230104054031 https://jknselangor.moh.gov.my/images/2022/Denggi/ME40.pdf",
    ]
    df = build_manifest([], wayback)
    assert len(df) == 1
    assert df.loc[0, "wayback_timestamp"] == "20230104054031"


def test_site_wins_over_archive():
    site = ["/images/2025/Denggi%20ME/ME51_25.pdf"]
    wayback = ["20260105041711 https://jknselangor.moh.gov.my/images/2025/Denggi%20ME/ME51_25.pdf"]
    df = build_manifest(site, wayback)
    assert len(df) == 1
    assert df.loc[0, "source"] == "site"


def test_non_weekly_files_are_ignored():
    wayback = ["20240101000000 https://jknselangor.moh.gov.my/images/2024/denggi/poster.pdf"]
    site = ["/images/2026/denggi/ME1_26.pdf"]
    df = build_manifest(site, wayback)
    assert list(df["local_name"]) == ["2026__ME1_26.pdf"]
