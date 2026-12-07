import pandas as pd

from denguewatch.ingest.collect_idengue_outbreaks import (
    clean_locality,
    parse_hotspots,
    parse_outbreaks,
    report_week,
    search_names,
    split_localities,
)

HOTSPOTS_HTML = """
<h4>Senarai lokaliti hotspot<BR>ME: 49 /2026</h4>
<table width="141%" id="myTable">
  <tr><th>NO</th><th>NEGERI</th><th>LOKALI WABAK</th><th>KUMULATIF KES</th>
      <th>TARIKH MULA WABAK</th><th>TEMPOH WABAK</th></tr>
  <tr><td>1</td><td>NEGERI SEMBILAN</td><td>TAMAN SATRIA</td><td>13</td><td>29-10-2026</td><td>35</td>
  <tr><td>2</td><td>SELANGOR</td><td>KLANG SENTRAL 01</td><td>8</td><td>30-10-2026</td><td>34</td>
</table>
"""

OUTBREAKS_HTML = """
<table id="myTable" align="center" id="contentpaneopen">
<tr><th style='text-align:center'>NO</th><th>LOKALITI</th></tr>
<tr><td>1</td><td>APPT AZALEA COURT,JALAN 7B,8-8D KAMPUNG BARU AMPANG</td></tr>
<tr><td>2</td><td>UITM DENGKIL</td></tr>
</table>
"""


def test_hotspots_keep_only_selangor_rows():
    hotspots = parse_hotspots(HOTSPOTS_HTML)
    assert hotspots["locality"].tolist() == ["KLANG SENTRAL 01"]
    assert hotspots.loc[0, "cumulative_cases"] == 8
    assert hotspots.loc[0, "outbreak_start"] == pd.Timestamp("2026-10-30")


def test_report_week_is_read_from_the_heading():
    assert report_week(HOTSPOTS_HTML) == 49


def test_outbreak_table_is_found_despite_two_ids():
    outbreaks = parse_outbreaks(OUTBREAKS_HTML)
    assert outbreaks["outbreak_number"].tolist() == [1, 1, 1, 2]


def test_street_numbers_after_a_comma_stay_with_their_place():
    assert split_localities("PJS 7/15 FLAT KOS RENDAH BLOK A,B,C,APPT AZALEA COURT") == [
        "PJS 7/15 FLAT KOS RENDAH BLOK A, B, C", "APPT AZALEA COURT"]


def test_a_street_name_after_a_comma_starts_a_new_place():
    assert split_localities("APPT AZALEA COURT,JALAN 7B") == ["APPT AZALEA COURT", "JALAN 7B"]


def test_clean_locality_expands_short_forms_and_drops_codes():
    assert clean_locality("E15. TMN PUCHONG UTAMA 7 (COURT 1) BLOK A, B, C") == "TAMAN PUCHONG UTAMA"
    assert clean_locality("KG BARU SG TERENTANG") == "KAMPUNG BARU SUNGAI TERENTANG"


def test_search_names_go_from_full_name_to_shorter_ones():
    assert search_names("APPT KENARI COURT PANDAN INDAH") == [
        "APARTMENT KENARI COURT PANDAN INDAH", "COURT PANDAN INDAH", "PANDAN INDAH"]


def test_shorter_names_made_only_of_common_words_are_skipped():
    assert search_names("JALAN BANGI INDAH TAMAN SRI INDAH") == ["JALAN BANGI INDAH TAMAN SRI INDAH"]
