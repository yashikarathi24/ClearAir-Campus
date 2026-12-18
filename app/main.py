import sys
from pathlib import Path

# Add the project root directory to Python's import path
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
    
import streamlit as st
import plotly.express as px
import pandas as pd

from src.air_quality import LOCATIONS, fetch_air_quality
from src.recommendation import (
    calculate_air_quality_score,
    find_best_windows,
    get_air_quality_category
)


# =====================================================
# PAGE CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="ClearAir Campus",
    page_icon="🌿",
    layout="wide"
)

POLLUTANTS = [
    "european_aqi",
    "pm2_5",
    "pm10",
    "nitrogen_dioxide",
    "ozone"
]

ACTIVITIES = [
    "Walking",
    "Running",
    "Cycling",
    "Sports",
    "Outdoor Classes"
]


# =====================================================
# CUSTOM DESIGN
# =====================================================

st.markdown("""
<style>
.stApp {
    background-color: #0b1220;
    color: #f1f5f9;
}

.hero {
    padding: 25px;
    border-radius: 16px;
    background: linear-gradient(120deg, #123b35, #102b45);
    border: 1px solid #285b54;
    margin-bottom: 22px;
}

.hero h1 {
    color: #a7f3d0;
    font-size: 38px;
}

.hero p {
    color: #d1fae5;
}

div[data-testid="stMetric"] {
    background-color: #172235;
    padding: 15px;
    border-radius: 12px;
}
</style>
""", unsafe_allow_html=True)


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def get_forecast_coordinates(metadata):
    """
    Support different metadata structures returned by
    earlier and current versions of the AWS Lambda API.
    """

    coordinates = metadata.get("coordinates") or {}
    provider_coordinates = metadata.get("provider_coordinates") or {}
    requested_coordinates = metadata.get("requested_coordinates") or {}

    latitude = (
        provider_coordinates.get("latitude")
        or coordinates.get("latitude")
        or metadata.get("latitude")
        or metadata.get("requested_latitude")
        or requested_coordinates.get("latitude")
    )

    longitude = (
        provider_coordinates.get("longitude")
        or coordinates.get("longitude")
        or metadata.get("longitude")
        or metadata.get("requested_longitude")
        or requested_coordinates.get("longitude")
    )

    return latitude, longitude


def display_value(value, decimals=1, suffix=""):
    """Safely format a numeric value for display."""

    if pd.isna(value):
        return "Unavailable"

    return f"{float(value):.{decimals}f}{suffix}"


def prepare_chart(df, columns):
    """Return only columns that contain usable forecast data."""

    available = [
        column for column in columns
        if column in df.columns and df[column].notna().any()
    ]

    return available


def style_chart(fig):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#0b1220",
        plot_bgcolor="#172235",
        font=dict(color="#f1f5f9"),
        margin=dict(l=20, r=20, t=60, b=20)
    )
    return fig


# =====================================================
# DATA FETCHING AND CACHING
# =====================================================

@st.cache_data(ttl=1800)
def load_data(latitude, longitude):
    return fetch_air_quality(latitude, longitude)


def fetch_city_data(city):
    coordinates = LOCATIONS[city]

    return load_data(
        coordinates["latitude"],
        coordinates["longitude"]
    )


# =====================================================
# SIDEBAR NAVIGATION
# =====================================================

with st.sidebar:

    st.title("🌿 ClearAir")
    st.caption("Winter Outdoor Intelligence")

    page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "Compare Locations",
            "How It Works",
            "About"
        ]
    )

    st.divider()

    st.caption("WINTER HACKS 2026")
    st.caption("Environmental Intelligence Platform")


# =====================================================
# HERO SECTION
# =====================================================

st.markdown("""
<div class="hero">
    <h1>ClearAir Campus 🌿</h1>
    <p>
        Make smarter outdoor activity decisions using
        environmental forecasts and transparent data.
    </p>
</div>
""", unsafe_allow_html=True)


# =====================================================
# DASHBOARD
# =====================================================

if page == "Dashboard":

    st.subheader("Explore Outdoor Conditions")

    col1, col2 = st.columns(2)

    with col1:
        location = st.selectbox(
            "📍 Select Location",
            list(LOCATIONS.keys())
        )

    with col2:
        activity = st.selectbox(
            "🏃 Select Activity",
            ACTIVITIES
        )

    analyse = st.button(
        "Analyse Outdoor Conditions",
        type="primary",
        use_container_width=True
    )

    if analyse:

        with st.spinner("Retrieving environmental forecasts through AWS..."):

            try:
                df, metadata = fetch_city_data(location)

                st.session_state["air_data"] = df
                st.session_state["metadata"] = metadata
                st.session_state["location"] = location
                st.session_state["activity"] = activity

            except Exception as error:
                st.error(f"Unable to retrieve forecast: {error}")

    # -------------------------------------------------
    # DISPLAY RESULTS
    # -------------------------------------------------

    if "air_data" in st.session_state:

        df = st.session_state["air_data"].copy()
        metadata = st.session_state["metadata"]

        selected_location = st.session_state["location"]
        selected_activity = st.session_state["activity"]

        # Ensure timestamps are datetime values
        df["time"] = pd.to_datetime(df["time"], errors="coerce")
        df = df.dropna(subset=["time"]).sort_values("time")

        # Ensure pollutant columns are numeric
        for pollutant in POLLUTANTS:
            if pollutant not in df.columns:
                df[pollutant] = float("nan")

            df[pollutant] = pd.to_numeric(
                df[pollutant],
                errors="coerce"
            )

        # Use the current local hour as the forecast reference
        current_hour = (
            pd.Timestamp.now(tz="Asia/Kolkata")
            .tz_localize(None)
            .floor("h")
        )

        df = df[df["time"] >= current_hour].copy()
        df = df.reset_index(drop=True)

        if df.empty:
            st.warning(
                "No current or future forecast records are available. "
                "Please refresh the forecast."
            )
            st.stop()

        st.divider()

        # -------------------------------------------------
        # FORECAST HEADER
        # -------------------------------------------------

        st.subheader(
            f"Environmental Forecast — {selected_location}"
        )

        st.caption(f"Selected activity: {selected_activity}")

        first = df.iloc[0]

        forecast_time = first["time"].strftime(
            "%d %b %Y, %I:%M %p"
        )

        st.caption(
            f"Next available forecast hour: {forecast_time} IST"
        )

        # -------------------------------------------------
        # ENVIRONMENTAL INDICATORS
        # -------------------------------------------------

        st.subheader("Environmental Indicators")

        m1, m2, m3 = st.columns(3)

        with m1:
            aqi = first["european_aqi"]

            st.metric(
                "Next Forecast Hour — European AQI",
                display_value(aqi, 0)
            )

            if pd.notna(aqi):
                st.caption(get_air_quality_category(aqi))

        with m2:
            st.metric(
                "Next Forecast Hour — PM2.5",
                display_value(first["pm2_5"], 1, " µg/m³")
            )

        with m3:
            st.metric(
                "Next Forecast Hour — PM10",
                display_value(first["pm10"], 1, " µg/m³")
            )

        st.info(
            "These values represent the next available forecast hour. "
            "They are model-based forecasts, not live ground-level "
            "monitoring-station observations."
        )

        st.divider()

        # -------------------------------------------------
        # RECOMMENDED TIME WINDOWS
        # -------------------------------------------------

        st.subheader("Recommended Forecast Windows")

        st.caption(
            "Time windows are ranked using the available pollutant "
            "forecast values. Lower scores indicate comparatively "
            "lower forecast pollution within this location's forecast."
        )

        window_hours = st.selectbox(
            "Duration of outdoor activity",
            [1, 2, 3],
            index=1,
            format_func=lambda x: f"{x} hour(s)"
        )

        try:
            recommendations = find_best_windows(
                df,
                window_hours=window_hours,
                top_n=5
            )

            if recommendations.empty:
                st.warning(
                    "No continuous forecast windows were available "
                    "for this duration."
                )
            else:
                st.dataframe(
                    recommendations,
                    use_container_width=True,
                    hide_index=True
                )

        except (ValueError, KeyError, TypeError) as error:
            st.warning(
                f"Unable to calculate recommended windows: {error}"
            )

        st.caption(
            "These are comparative forecast rankings, not guarantees "
            "that outdoor conditions are safe or medically suitable."
        )

        st.divider()

        # -------------------------------------------------
        # AQI FORECAST CHART
        # -------------------------------------------------

        st.subheader("Hourly European AQI Forecast")

        available_aqi = prepare_chart(df, ["european_aqi"])

        if available_aqi:
            fig_aqi = px.line(
                df,
                x="time",
                y="european_aqi",
                markers=True,
                title="European AQI over the forecast period",
                labels={
                    "time": "Forecast Time",
                    "european_aqi": "European AQI"
                }
            )

            st.plotly_chart(
                style_chart(fig_aqi),
                use_container_width=True
            )
        else:
            st.warning("European AQI forecast is unavailable.")

        # -------------------------------------------------
        # PARTICULATE MATTER CHART
        # -------------------------------------------------

        st.subheader("Particulate Matter Forecast")

        pm_columns = prepare_chart(df, ["pm2_5", "pm10"])

        if pm_columns:
            fig_pm = px.line(
                df,
                x="time",
                y=pm_columns,
                labels={
                    "time": "Forecast Time",
                    "value": "Concentration (µg/m³)",
                    "variable": "Pollutant"
                },
                title="PM2.5 vs PM10"
            )

            st.plotly_chart(
                style_chart(fig_pm),
                use_container_width=True
            )
        else:
            st.warning("Particulate matter forecast is unavailable.")

        # -------------------------------------------------
        # OTHER POLLUTANTS
        # -------------------------------------------------

        st.subheader("Other Pollutants")

        gas_columns = prepare_chart(
            df,
            ["nitrogen_dioxide", "ozone"]
        )

        if gas_columns:
            fig_gas = px.line(
                df,
                x="time",
                y=gas_columns,
                labels={
                    "time": "Forecast Time",
                    "value": "Concentration (µg/m³)",
                    "variable": "Pollutant"
                },
                title="Nitrogen Dioxide and Ozone Forecast"
            )

            st.plotly_chart(
                style_chart(fig_gas),
                use_container_width=True
            )
        else:
            st.warning("Other pollutant forecasts are unavailable.")

        # -------------------------------------------------
        # HOURLY FORECAST TABLE
        # -------------------------------------------------

        st.subheader("Hourly Forecast Records")

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        # -------------------------------------------------
        # DATA TRANSPARENCY
        # -------------------------------------------------

        st.divider()

        st.subheader("Data Transparency")

        st.write(
            f"**Source:** {metadata.get('source', 'Open-Meteo Air Quality API')}"
        )

        st.write(
            f"**Data type:** {metadata.get('data_type', 'Model-based hourly forecast')}"
        )

        st.write(
            f"**Timezone:** {metadata.get('timezone', 'Asia/Kolkata')}"
        )

        st.write(
            f"**Forecast records available:** {len(df)}"
        )

        latitude, longitude = get_forecast_coordinates(metadata)

        if latitude is not None and longitude is not None:
            st.write(
                f"**Forecast coordinates:** {latitude}, {longitude}"
            )
        else:
            st.write(
                "**Forecast coordinates:** Not provided by the API"
            )

        completeness = metadata.get("data_completeness_percent")

        if completeness is not None:
            st.write(
                f"**Data completeness:** {completeness}%"
            )

        retrieved_at = metadata.get("retrieved_at_utc")

        if retrieved_at:
            st.write(
                f"**Retrieved at (UTC):** {retrieved_at}"
            )

        st.caption(
            "ClearAir uses model-based forecast data. These values "
            "do not represent direct ground-level monitoring-station "
            "observations. Forecasts may differ from local conditions."
        )

        # -------------------------------------------------
        # TEMPORARY DEBUG SECTION
        # Remove this expander before the final public demo.
        # -------------------------------------------------

        with st.expander("Temporary API Debug Information"):
            st.write("API metadata returned by AWS:")
            st.json(metadata)

            st.write("Forecast data preview:")
            st.dataframe(df.head(5), use_container_width=True)


# =====================================================
# COMPARE LOCATIONS
# =====================================================

elif page == "Compare Locations":

    st.subheader("Compare Locations")

    st.write(
        "Compare the next available forecast across "
        "the supported NCR locations."
    )

    if st.button(
        "Compare All Locations",
        type="primary",
        use_container_width=True
    ):

        comparison_rows = []

        progress = st.progress(0)

        for index, city in enumerate(LOCATIONS.keys()):

            try:
                city_df, city_metadata = fetch_city_data(city)

                city_df["time"] = pd.to_datetime(
                    city_df["time"],
                    errors="coerce"
                )

                city_df = city_df.dropna(subset=["time"])
                city_df = city_df.sort_values("time")

                now = (
                    pd.Timestamp.now(tz="Asia/Kolkata")
                    .tz_localize(None)
                    .floor("h")
                )

                future_df = city_df[
                    city_df["time"] >= now
                ]

                if future_df.empty:
                    continue

                next_hour = future_df.iloc[0]

                comparison_rows.append({
                    "Location": city,
                    "Forecast time": next_hour["time"],
                    "European AQI": next_hour.get("european_aqi"),
                    "PM2.5 (µg/m³)": next_hour.get("pm2_5"),
                    "PM10 (µg/m³)": next_hour.get("pm10")
                })

            except Exception as error:
                st.warning(
                    f"Could not retrieve {city}: {error}"
                )

            progress.progress((index + 1) / len(LOCATIONS))

        if comparison_rows:

            comparison_df = pd.DataFrame(comparison_rows)

            st.session_state["comparison_data"] = comparison_df

        else:
            st.error("No comparison data could be retrieved.")

    if "comparison_data" in st.session_state:

        comparison_df = st.session_state["comparison_data"]

        st.subheader("Location Comparison")

        st.dataframe(
            comparison_df,
            use_container_width=True,
            hide_index=True
        )

        if comparison_df["European AQI"].notna().any():

            fig_compare = px.bar(
                comparison_df,
                x="Location",
                y="European AQI",
                color="Location",
                title="Next Forecast Hour — European AQI Comparison"
            )

            st.plotly_chart(
                style_chart(fig_compare),
                use_container_width=True
            )

            st.caption(
                "A lower forecast AQI indicates comparatively lower "
                "forecast pollution among the locations shown. "
                "This comparison does not establish that a location "
                "is safe for outdoor activity."
            )


# =====================================================
# HOW IT WORKS
# =====================================================

elif page == "How It Works":

    st.subheader("How ClearAir Works")

    st.markdown("""
    1. **Select a location:** Choose Gurugram, Delhi, Noida or Faridabad.
    2. **Choose an activity:** Select the outdoor activity you are planning.
    3. **Retrieve forecasts:** ClearAir requests hourly forecast data
       through its AWS API Gateway endpoint.
    4. **AWS Lambda processing:** The Lambda function retrieves
       environmental forecast data from Open-Meteo and returns
       structured results.
    5. **Explore indicators:** View European AQI, PM2.5, PM10,
       nitrogen dioxide and ozone forecasts.
    6. **Compare forecast windows:** Review comparatively lower
       pollution forecast periods.
    7. **Understand limitations:** Review data sources, timestamps,
       completeness and forecast limitations.
    """)

    st.info(
        "The current system uses model-based forecasts. It does not "
        "claim to provide live monitoring-station measurements."
    )


# =====================================================
# ABOUT
# =====================================================

elif page == "About":

    st.subheader("About ClearAir Campus")

    st.write("""
    ClearAir Campus is an environmental intelligence platform
    designed to help campus communities make informed outdoor
    activity decisions during periods of air pollution.

    The platform combines hourly environmental forecasts,
    multi-location comparison, forecast-window analysis and
    transparent data reporting.

    Its backend uses AWS API Gateway and AWS Lambda to retrieve
    and process forecast data from the Open-Meteo Air Quality API.
    """)

    st.subheader("Technology Stack")

    st.markdown("""
    - **Frontend:** Streamlit
    - **Backend:** AWS Lambda
    - **API Layer:** Amazon API Gateway
    - **Environmental Data:** Open-Meteo Air Quality API
    - **Data Processing:** Python and Pandas
    - **Visualisation:** Plotly
    """)


# =====================================================
# FOOTER
# =====================================================

st.divider()

st.caption(
    "ClearAir Campus | Winter Hacks 2026 | "
    "Environmental Intelligence"
)