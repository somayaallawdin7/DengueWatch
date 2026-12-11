import os

import pandas as pd
import pydeck
import requests
import streamlit as st

API_URL = os.environ.get("DENGUEWATCH_API_URL", "http://localhost:8000")

RISK_COLORS = {"normal": [46, 160, 67], "high": [242, 166, 0], "very high": [214, 40, 40]}
RISK_ORDER = {"very high": 0, "high": 1, "normal": 2}


@st.cache_data(ttl=600)
def from_api(path, **params):
    response = requests.get(API_URL + path, params=params, timeout=120)
    response.raise_for_status()
    return response.json()


st.set_page_config(page_title="DengueWatch Selangor", layout="wide")
st.title("DengueWatch Selangor")

waiting_message = ("Loading the latest results. If nobody has opened the app for a while, "
                   "the API needs about a minute to wake up.")
try:
    with st.spinner(waiting_message):
        weeks = from_api("/weeks")
except (requests.ConnectionError, requests.Timeout):
    st.error(f"Cannot reach the API at {API_URL}. On your own computer, start it with: uvicorn denguewatch.api:app")
    st.stop()
if not weeks:
    st.warning("No weekly results yet. Run: python -m denguewatch.weekly_update")
    st.stop()

week = st.sidebar.selectbox("Results from", list(reversed(weeks)),
                            format_func=lambda name: name.replace("_W", " week "))
weeks_ahead = st.sidebar.radio("Forecast", [2, 4], format_func=lambda number: f"{number} weeks ahead")

summary = from_api("/summary", week=week)
forecasts = pd.DataFrame(from_api("/forecasts", week=week, weeks_ahead=weeks_ahead))
forecasts["order"] = forecasts["risk_level"].map(RISK_ORDER)
forecasts = forecasts.sort_values(["order", "forecast_cases"], ascending=[True, False])
forecast_week = forecasts.iloc[0]

st.caption(f"Case data up to week {summary['latest_data_week']} of {summary['latest_data_year']} "
           f"(week starting {summary['latest_data_week_start']}). Forecast for week {forecast_week['target_week']} "
           f"of {forecast_week['target_year']}, starting {forecast_week['target_week_start']}.")

districts = from_api("/districts")
for district_shape in districts["features"]:
    forecast = forecasts[forecasts["district"] == district_shape["properties"]["district"]].iloc[0]
    district_shape["properties"]["color"] = RISK_COLORS[forecast["risk_level"]]
    district_shape["properties"]["label"] = (f"{forecast['risk_level']} risk, "
                                             f"about {forecast['forecast_cases']:.0f} cases forecast")

sites = from_api("/sites", week=week, limit=100)
site_table = pd.DataFrame([site["properties"] for site in sites["features"]])
site_table["label"] = "site " + site_table["site_id"] + ", score " + site_table["risk_score"].astype(str)

district_layer = pydeck.Layer("GeoJsonLayer", districts, get_fill_color="properties.color", opacity=0.35,
                              get_line_color=[255, 255, 255], line_width_min_pixels=1, pickable=True)
site_layer = pydeck.Layer("ScatterplotLayer", site_table, get_position=["longitude", "latitude"], get_radius=300,
                          get_fill_color=[40, 40, 40], radius_min_pixels=3, pickable=True)
view = pydeck.ViewState(latitude=3.2, longitude=101.45, zoom=8.3)

map_column, table_column = st.columns([4, 5])
with map_column:
    st.pydeck_chart(pydeck.Deck(layers=[district_layer, site_layer], initial_view_state=view, map_style="light",
                                tooltip={"html": "<b>{district}</b><br>{label}"}))
    st.caption("Colour shows the district's risk level. Dots are the 100 highest-ranked construction sites.")
with table_column:
    number_columns = ["forecast_cases", "average_last_4_weeks", "high_from", "very_high_from"]
    table = forecasts[["district", "risk_level"] + number_columns].copy()
    table[number_columns] = table[number_columns].round().astype(int)
    table.columns = ["District", "Risk", "Forecast", "Recent average", "High from", "Very high from"]
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("A district is high risk when the forecast reaches one of its 25% busiest weeks of the last 3 years, "
               "and very high at its 10% busiest.")

st.header("District details")
district = st.selectbox("District", forecasts["district"])
district_forecast = forecasts[forecasts["district"] == district].iloc[0]
st.write(f"**{district}**: {district_forecast['risk_level']} risk. "
         f"About {district_forecast['forecast_cases']:.0f} cases forecast, "
         f"compared with {district_forecast['average_last_4_weeks']:.0f} a week on average over the last 4 weeks.")

reasons = from_api("/reasons", week=week, district=district, weeks_ahead=weeks_ahead)
st.subheader("Why")
st.write("Main things that moved the forecast up or down from the last 4 weeks' average:")
for reason in reasons:
    if reason["effect_pct"] >= 0:
        st.write(f"- {reason['reason']}: up {reason['effect_pct']:.1f}%")
    else:
        st.write(f"- {reason['reason']}: down {-reason['effect_pct']:.1f}%")

st.subheader("Construction sites to inspect")
district_sites = from_api("/sites", week=week, district=district, limit=20)
if not district_sites["features"]:
    st.write("No newly cleared sites of 1 hectare or more were found in this district.")
else:
    inspection_list = pd.DataFrame([site["properties"] for site in district_sites["features"]])
    inspection_list = inspection_list[["rank", "site_id", "risk_score", "area_ha", "population_within_1km",
                                       "reasons", "latitude", "longitude"]].copy()
    inspection_list["population_within_1km"] = inspection_list["population_within_1km"].round().astype(int)
    inspection_list.columns = ["Rank", "Site", "Score", "Area (ha)", "People within 1 km", "Reasons",
                               "Latitude", "Longitude"]
    st.dataframe(inspection_list, hide_index=True, width="stretch")
    st.download_button("Download this list", inspection_list.to_csv(index=False),
                       file_name=f"sites_{district.replace(' ', '_')}_{week}.csv")
    st.caption("Sites are ranked across Selangor using the 2-week forecast, people living nearby, bare earth, "
               "standing water and size. Rank 1 is the highest priority.")

st.header("Weekly report")
language = st.radio("Language", ["en", "ms"], horizontal=True,
                    format_func=lambda code: "English" if code == "en" else "Bahasa Melayu")
try:
    report = from_api("/report", week=week, language=language)
except requests.HTTPError:
    st.write("There is no report for this week yet.")
else:
    st.download_button("Download report", report["text"], file_name=f"denguewatch_report_{week}_{language}.md")
    with st.container(border=True):
        st.markdown(report["text"])
