
import sys
from pathlib import Path

# Add project root to Python import path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import plotly.express as px
import pandas as pd

from src.air_quality import LOCATIONS, fetch_air_quality

# =====================================================
# AIR QUALITY CATEGORY
# =====================================================

def get_air_quality_category(aqi):

    if pd.isna(aqi):
        return "Unavailable"

    aqi = float(aqi)

    if aqi <= 20:
        return "Good"
    elif aqi <= 40:
        return "Fair"
    elif aqi <= 60:
        return "Moderate"
    elif aqi <= 80:
        return "Poor"
    elif aqi <= 100:
        return "Very Poor"
    else:
        return "Extremely Poor"

# =====================================================
# PAGE CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="ClearAir Campus",
    page_icon="🌿",
    layout="wide"
)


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

.recommendation-card {
    background: #172b36;
    border: 1px solid #285b54;
    padding: 18px;
    border-radius: 12px;
    margin-bottom: 12px;
}

.recommendation-card h4 {
    color: #a7f3d0;
}

</style>
""", unsafe_allow_html=True)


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
# DATA FETCHING AND CACHING
# =====================================================

@st.cache_data(ttl=1800)
def load_data(latitude, longitude):

    return fetch_air_quality(
        latitude,
        longitude
    )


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
            [
                "Walking",
                "Running",
                "Cycling",
                "Sports",
                "Outdoor Classes"
            ]
        )

    # -------------------------------------------------
    # ANALYSE BUTTON
    # -------------------------------------------------

    if st.button(
        "Analyse Outdoor Conditions",
        type="primary",
        use_container_width=True
    ):

        coordinates = LOCATIONS[location]

        with st.spinner(
            "Retrieving environmental forecasts..."
        ):

            try:

                df, metadata = load_data(
                    coordinates["latitude"],
                    coordinates["longitude"]
                )

                st.session_state["air_data"] = df
                st.session_state["metadata"] = metadata
                st.session_state["location"] = location
                st.session_state["activity"] = activity

            except Exception as error:

                st.error(
                    f"Unable to retrieve data: {error}"
                )

    # -------------------------------------------------
    # DISPLAY RESULTS
    # -------------------------------------------------

    if "air_data" in st.session_state:

        df = st.session_state["air_data"].copy()

        metadata = st.session_state["metadata"]

        selected_location = st.session_state["location"]

        selected_activity = st.session_state["activity"]

        # -------------------------------------------------
        # FORECAST HOUR CORRECTION
        # -------------------------------------------------

        current_hour = (
            pd.Timestamp.now(tz="Asia/Kolkata")
            .tz_localize(None)
            .floor("h")
        )

        df["time"] = pd.to_datetime(df["time"])

        # Retain only current and future forecast records
        df = df[df["time"] >= current_hour].copy()

        df = df.sort_values("time").reset_index(drop=True)

        if df.empty:

            st.warning(
                "No current or future forecast records available. "
                "Please refresh the forecast."
            )

            st.stop()

        # -------------------------------------------------
        # FORECAST HEADER
        # -------------------------------------------------

        st.divider()

        st.subheader(
            f"Environmental Forecast — {selected_location}"
        )

        st.caption(
            f"Selected activity: {selected_activity}"
        )

        first = df.iloc[0]

        forecast_time = first["time"].strftime(
            "%d %b %Y, %I:%M %p"
        )

        st.caption(
            f"Next available forecast hour: {forecast_time} IST"
        )

        # -------------------------------------------------
        # KEY ENVIRONMENTAL METRICS
        # -------------------------------------------------

        st.subheader("Environmental Indicators")

        m1, m2, m3 = st.columns(3)

        with m1:

            aqi = first["european_aqi"]

            st.metric(
                "Next Forecast Hour — European AQI",
                round(aqi)
            )

            st.caption(
                get_air_quality_category(aqi)
            )

        with m2:

            st.metric(
                "Next Forecast Hour — PM2.5",
                f"{first['pm2_5']:.1f} µg/m³"
            )

        with m3:

            st.metric(
                "Next Forecast Hour — PM10",
                f"{first['pm10']:.1f} µg/m³"
            )

        st.info(
            "These values represent the next available forecast hour. "
            "They are model-based forecasts, not live ground-level "
            "monitoring-station observations."
        )

        st.divider()

        # =================================================
        # INTELLIGENT OUTDOOR WINDOW RECOMMENDATIONS
        # =================================================

        st.subheader("🌿 Recommended Outdoor Time Windows")

        st.write(
            "ClearAir analyses consecutive forecast hours "
            "to identify periods with comparatively lower "
            "predicted pollution."
        )

        with st.spinner("Finding better forecast windows..."):

            try:

                recommendations = find_best_windows(
                    df,
                    window_hours=2,
                    top_n=5
                )

                if recommendations.empty:

                    st.warning(
                        "Unable to identify suitable consecutive "
                        "forecast windows from the available data."
                    )

                else:

                    st.caption(
                        "Ranked by relative pollution score. "
                        "A lower score means comparatively lower "
                        "pollution within this forecast period."
                    )

                    # Best available window
                    best = recommendations.iloc[0]

                    st.markdown(
                        "### ⭐ Best-ranked forecast window"
                    )

                    best_start = pd.to_datetime(
                        best["start_time"]
                    )

                    best_end = pd.to_datetime(
                        best["end_time"]
                    )

                    c1, c2, c3 = st.columns(3)

                    with c1:

                        st.metric(
                            "Start",
                            best_start.strftime("%d %b, %I:%M %p")
                        )

                    with c2:

                        st.metric(
                            "End",
                            best_end.strftime("%d %b, %I:%M %p")
                        )

                    with c3:

                        st.metric(
                            "Relative Pollution Score",
                            f"{best['pollution_score']:.1f}/100"
                        )

                    st.success(
                        f"This is the lowest-scoring consecutive "
                        f"two-hour window among the forecast periods "
                        f"analysed for {selected_location}."
                    )

                    # All recommended windows
                    st.markdown(
                        "### Other comparatively better windows"
                    )

                    display_recommendations = recommendations.copy()

                    display_recommendations["start_time"] = (
                        pd.to_datetime(
                            display_recommendations["start_time"]
                        ).dt.strftime("%d %b %Y, %I:%M %p")
                    )

                    display_recommendations["end_time"] = (
                        pd.to_datetime(
                            display_recommendations["end_time"]
                        ).dt.strftime("%d %b %Y, %I:%M %p")
                    )

                    display_recommendations = (
                        display_recommendations.rename(
                            columns={
                                "start_time": "Start Time",
                                "end_time": "End Time",
                                "pollution_score": "Relative Score",
                                "avg_european_aqi": "Average European AQI",
                                "avg_pm2_5": "Average PM2.5",
                                "avg_pm10": "Average PM10"
                            }
                        )
                    )

                    st.dataframe(
                        display_recommendations,
                        use_container_width=True,
                        hide_index=True
                    )

                    st.caption(
                        "Important: The relative score is a "
                        "project-specific ranking, not an official AQI "
                        "or health-risk score. These recommendations "
                        "do not guarantee that outdoor activity is safe. "
                        "The selected activity does not yet change the "
                        "ranking algorithm."
                    )

            except Exception as error:

                st.error(
                    f"Unable to generate recommendations: {error}"
                )

        st.divider()

        # -------------------------------------------------
        # AQI FORECAST CHART
        # -------------------------------------------------

        st.subheader("Hourly European AQI Forecast")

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

        fig_aqi.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0b1220",
            plot_bgcolor="#172235"
        )

        st.plotly_chart(
            fig_aqi,
            use_container_width=True
        )

        # -------------------------------------------------
        # PARTICULATE MATTER CHART
        # -------------------------------------------------

        st.subheader("Particulate Matter Forecast")

        fig_pm = px.line(
            df,
            x="time",
            y=["pm2_5", "pm10"],
            labels={
                "time": "Forecast Time",
                "value": "Concentration (µg/m³)",
                "variable": "Pollutant"
            },
            title="PM2.5 vs PM10"
        )

        fig_pm.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0b1220",
            plot_bgcolor="#172235"
        )

        st.plotly_chart(
            fig_pm,
            use_container_width=True
        )

        # -------------------------------------------------
        # OTHER POLLUTANTS
        # -------------------------------------------------

        st.subheader("Other Pollutants")

        fig_gas = px.line(
            df,
            x="time",
            y=[
                "nitrogen_dioxide",
                "ozone"
            ],
            labels={
                "time": "Forecast Time",
                "value": "Concentration (µg/m³)",
                "variable": "Pollutant"
            },
            title="Nitrogen Dioxide and Ozone Forecast"
        )

        fig_gas.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0b1220",
            plot_bgcolor="#172235"
        )

        st.plotly_chart(
            fig_gas,
            use_container_width=True
        )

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
            f"**Source:** {metadata['source']}"
        )

        st.write(
            f"**Data type:** {metadata['data_type']}"
        )

        st.write(
            f"**Timezone:** {metadata['timezone']}"
        )

        st.write(
            f"**Forecast records available:** {len(df)}"
        )

        st.write(
            f"**Forecast coordinates:** "
            f"{metadata['latitude']}, {metadata['longitude']}"
        )

        st.caption(
            "ClearAir uses model-based forecast data. "
            "These values do not represent direct ground "
            "monitoring-station observations."
        )


# =====================================================
# COMPARE LOCATIONS
# =====================================================

elif page == "Compare Locations":

    st.subheader("Compare Locations")

    st.info(
        "Multi-location environmental comparison "
        "will be implemented in the next development phase."
    )


# =====================================================
# HOW IT WORKS
# =====================================================

elif page == "How It Works":

    st.subheader("How ClearAir Works")

    st.markdown("""
    1. Select your location.
    2. Choose your outdoor activity.
    3. Retrieve hourly environmental forecasts.
    4. Explore pollutant trends.
    5. Identify comparatively better forecast windows.
    6. Review data sources and limitations.
    7. Compare locations and time windows.
    """)


# =====================================================
# ABOUT
# =====================================================

elif page == "About":

    st.subheader("About ClearAir Campus")

    st.write("""
    ClearAir Campus is an environmental intelligence
    platform designed to help campus communities make
    informed outdoor activity decisions during periods
    of winter air pollution.

    The platform combines environmental forecasting,
    transparent data interpretation and intelligent
    recommendations.
    """)


# =====================================================
# FOOTER
# =====================================================

st.divider()

st.caption(
    "ClearAir Campus | Winter Hacks 2026 | "
    "Environmental Intelligence"
)