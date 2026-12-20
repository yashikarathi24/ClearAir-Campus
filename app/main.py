
import sys
import os
import requests
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import pandas as pd
import plotly.express as px

from src.air_quality import (
    LOCATIONS,
    load_city_air_quality,
    send_alert_email_request,
)

from src.recommendation import (
    get_air_quality_category,
    prepare_recommendations,
    prepare_forecast,
    display_value,
)
from src.alerts import (
    filter_upcoming_windows,
    detect_smart_alerts,
)

from dotenv import load_dotenv

load_dotenv()

CLEARAIR_API_URL = os.getenv("CLEARAIR_API_URL", "").strip()
ALERT_API_TOKEN = os.getenv("ALERT_API_TOKEN", "").strip()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(
    dotenv_path=PROJECT_ROOT / ".env",
    override=True
)

CLEARAIR_API_URL = os.getenv("CLEARAIR_API_URL", "").strip()


# =====================================================
# PAGE CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="ClearAir Campus",
    layout="wide",
)

POLLUTANTS = [
    "european_aqi",
    "pm2_5",
    "pm10",
    "nitrogen_dioxide",
    "ozone",
]

ACTIVITIES = [
    "Walking",
    "Running",
    "Cycling",
    "Sports",
    "Outdoor Classes",
]

TIMEZONE = "Asia/Kolkata"
RECOMMENDATION_DURATION = 2


# =====================================================
# DESIGN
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

.status-panel {
    background: #172235;
    border: 1px solid #285b54;
    border-radius: 12px;
    padding: 18px;
    margin: 12px 0;
}

.alert-card {
    background: #172235;
    border: 1px solid #475569;
    border-radius: 12px;
    padding: 16px;
    margin-bottom: 12px;
}
</style>
""", unsafe_allow_html=True)


# =====================================================
# HELPERS
# =====================================================

def send_alert_email_request(city):
    """Trigger the authenticated AWS Lambda email-alert action."""
    alert_token = os.getenv("ALERT_API_TOKEN", "").strip()

    if not alert_token:
        raise RuntimeError(
            "ALERT_API_TOKEN is missing. Add it to your local .env file "
            "using the same secret configured in AWS Lambda, then restart Streamlit."
        )

    if not CLEARAIR_API_URL:
        raise RuntimeError(
            "CLEARAIR_API_URL is missing from your .env file."
        )

    try:
        response = requests.get(
            CLEARAIR_API_URL,
            params={"city": city, "action": "send_alert"},
            headers={"x-clearair-alert-token": alert_token},
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.exceptions.HTTPError as error:
        try:
            details = error.response.json()
        except (ValueError, AttributeError):
            details = error.response.text if error.response is not None else str(error)
        raise RuntimeError(f"AWS alert request failed: {details}") from error
    except requests.exceptions.RequestException as error:
        raise RuntimeError(f"Could not contact the AWS alert endpoint: {error}") from error
    except ValueError as error:
        raise RuntimeError("AWS returned an invalid JSON alert response.") from error

    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected AWS alert response format.")

    if payload.get("error"):
        raise RuntimeError(payload["error"])

    return payload


def get_current_time():
    return pd.Timestamp.now(tz=TIMEZONE).tz_localize(None)


def style_chart(fig):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#0b1220",
        plot_bgcolor="#172235",
        font=dict(color="#f1f5f9"),
        margin=dict(l=20, r=20, t=60, b=20),
    )
    return fig


def available_columns(df, columns):
    return [
        column for column in columns
        if column in df.columns and df[column].notna().any()
    ]


def load_future_forecast(city):
    df, metadata, best_windows = load_city_air_quality(city)

    df = prepare_forecast(df)
    current_time = get_current_time()

    future_df = df[df["time"] > current_time].copy()
    future_df = future_df.reset_index(drop=True)

    # Remove expired recommendation windows.
    upcoming_windows = filter_upcoming_windows(best_windows)

    return future_df, metadata, upcoming_windows


def get_valid_recommendations(best_windows, duration=2):
    if not isinstance(best_windows, list):
        return []

    return [
        item for item in best_windows
        if isinstance(item, dict)
        and item.get("window_hours") == duration
        and item.get("start_time")
        and item.get("end_time")
    ]


def get_campus_status(aqi):
    if aqi is None or pd.isna(aqi):
        return (
            "Forecast unavailable",
            "There is not enough AQI data to determine the "
            "forecast status. Review local official updates."
        )

    aqi = float(aqi)

    if aqi <= 20:
        return (
            "Favourable forecast",
            "Forecast pollution is comparatively low. "
            "Continue routine monitoring."
        )

    if aqi <= 40:
        return (
            "Generally favourable forecast",
            "Conditions are comparatively favourable. "
            "Review updated forecasts before outdoor activities."
        )

    if aqi <= 60:
        return (
            "Caution — review outdoor plans",
            "Consider activity duration and intensity and "
            "review local public-health guidance."
        )

    if aqi <= 80:
        return (
            "High pollution forecast",
            "Consider indoor alternatives for strenuous "
            "outdoor activities."
        )

    if aqi <= 100:
        return (
            "Very high pollution forecast",
            "Prioritise indoor alternatives and follow "
            "applicable local public-health guidance."
        )

    return (
        "Extremely high pollution forecast",
        "Avoid scheduling strenuous outdoor activities and "
        "follow local public-health guidance."
    )


def generate_activity_recommendation(activity, aqi):

    if aqi is None or pd.isna(aqi):
        return {
            "activity": activity,
            "action": "Review manually",
            "priority": "Data unavailable",
            "reason": (
                "AQI data is unavailable. Review local conditions "
                "before scheduling this activity."
            ),
        }

    aqi = float(aqi)

    if aqi <= 20:
        action = "Continue with routine monitoring"
        priority = "Low"
        reason = (
            "The forecast European AQI is comparatively low. "
            "Continue monitoring conditions before the activity."
        )

    elif aqi <= 40:
        action = "Proceed with routine precautions"
        priority = "Low"
        reason = (
            "The forecast indicates comparatively favourable "
            "conditions. Recheck the forecast before the activity."
        )

    elif aqi <= 60:
        if activity in ["Running", "Sports", "Cycling"]:
            action = "Consider modifying or rescheduling"
            priority = "Moderate"
            reason = (
                "This activity can involve sustained physical "
                "exertion. Consider reducing intensity or reviewing "
                "a later forecast window."
            )
        else:
            action = "Review conditions before proceeding"
            priority = "Moderate"
            reason = (
                "Review the forecast and consider shorter outdoor "
                "sessions or an indoor alternative."
            )

    elif aqi <= 80:
        if activity in ["Running", "Sports", "Cycling"]:
            action = "Move indoors or reschedule"
            priority = "High"
            reason = (
                "Strenuous outdoor activity is not recommended "
                "by this operational rule at the current forecast "
                "level. Consider an indoor alternative."
            )
        else:
            action = "Prefer an indoor alternative"
            priority = "High"
            reason = (
                "Consider shifting this activity indoors or "
                "rescheduling it for a comparatively better "
                "forecast window."
            )

    elif aqi <= 100:
        action = "Prioritise indoor alternative"
        priority = "Very High"
        reason = (
            "The forecast indicates very high pollution. "
            "Move this activity indoors where possible and "
            "follow local public-health guidance."
        )

    else:
        action = "Avoid scheduling outdoors"
        priority = "Critical"
        reason = (
            "The forecast indicates extremely high pollution. "
            "Avoid scheduling this activity outdoors and "
            "follow local public-health guidance."
        )

    return {
        "activity": activity,
        "action": action,
        "priority": priority,
        "reason": reason,
    }


def generate_campus_recommendations(activities, aqi):
    return [
        generate_activity_recommendation(activity, aqi)
        for activity in activities
    ]


def get_pollutant_context(first):
    details = []

    pm25 = first.get("pm2_5")
    pm10 = first.get("pm10")

    if pd.notna(pm25):
        details.append(
            f"PM2.5 forecast: {float(pm25):.1f} µg/m³"
        )

    if pd.notna(pm10):
        details.append(
            f"PM10 forecast: {float(pm10):.1f} µg/m³"
        )

    return details


def show_forecast_metrics(df):
    if df.empty:
        st.warning("No upcoming forecast records are available.")
        return

    first = df.iloc[0]
    aqi = first["european_aqi"]

    m1, m2, m3 = st.columns(3)

    with m1:
        st.metric("European AQI", display_value(aqi, 0))
        if pd.notna(aqi):
            st.caption(get_air_quality_category(aqi))

    with m2:
        st.metric(
            "PM2.5",
            display_value(first["pm2_5"], 1, " µg/m³"),
        )

    with m3:
        st.metric(
            "PM10",
            display_value(first["pm10"], 1, " µg/m³"),
        )


def show_data_transparency(metadata, displayed_records):
    st.subheader("Data Transparency")

    st.write(
        f"**Source:** {metadata.get('source', 'Not provided')}"
    )

    st.write(
        f"**Data type:** {metadata.get('data_type', 'Not provided')}"
    )

    st.write(
        f"**Timezone:** {metadata.get('timezone', TIMEZONE)}"
    )

    st.write(
        f"**Forecast records displayed:** {displayed_records}"
    )

    st.write(
        f"**Forecast records returned by API:** "
        f"{metadata.get('forecast_records', 'Unavailable')}"
    )

    coordinates = metadata.get("coordinates", {})

    if coordinates:
        st.write(
            f"**Forecast coordinates:** "
            f"{coordinates.get('latitude', 'Unavailable')}, "
            f"{coordinates.get('longitude', 'Unavailable')}"
        )

    completeness = metadata.get("data_completeness_percent")

    if completeness is not None:
        st.write(f"**Data completeness:** {completeness}%")

    retrieved_at = metadata.get("retrieved_at_utc")

    if retrieved_at:
        st.write(f"**Retrieved at (UTC):** {retrieved_at}")

    st.caption(
        "ClearAir uses model-based forecasts, not direct live "
        "ground-level monitoring-station observations. Forecasts "
        "may differ from actual local conditions."
    )


def show_smart_alerts(alerts):

    st.subheader("Smart Campus Alerts")

    st.caption(
        "Alerts are generated from the available hourly forecast "
        "when the campus forecast is refreshed."
    )

    if not alerts:
        st.success(
            "No alert conditions were detected in the available "
            "forecast period."
        )
        return

    critical_count = sum(
        1 for alert in alerts
        if alert["severity"] == "Critical"
    )

    very_high_count = sum(
        1 for alert in alerts
        if alert["severity"] == "Very High"
    )

    high_count = sum(
        1 for alert in alerts
        if alert["severity"] == "High"
    )

    c1, c2, c3 = st.columns(3)

    c1.metric("Critical", critical_count)
    c2.metric("Very High", very_high_count)
    c3.metric("High", high_count)

    st.divider()

    for alert in alerts:

        if alert["severity"] == "Critical":
            st.error(
                f"**{alert['title']}**\n\n"
                f"Severity: {alert['severity']}\n\n"
                f"{alert['message']}"
            )

        elif alert["severity"] == "Very High":
            st.warning(
                f"**{alert['title']}**\n\n"
                f"Severity: {alert['severity']}\n\n"
                f"{alert['message']}"
            )

        else:
            with st.container(border=True):
                st.markdown(
                    f"### {alert['title']}"
                )

                st.write(
                    f"**Severity:** {alert['severity']}"
                )

                st.write(
                    f"**Alert type:** {alert['type']}"
                )

                st.write(alert["message"])



# =====================================================
# SIDEBAR
# =====================================================

with st.sidebar:

    st.title("ClearAir")
    st.caption("Winter Outdoor Intelligence")

    page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "Smart Location Planner",
            "Campus Admin",
            "Compare Locations",
            "How It Works",
            "About",
        ],
    )

    st.divider()
    st.caption("WINTER HACKS 2026")
    st.caption("Environmental Intelligence Platform")


# =====================================================
# HERO
# =====================================================

st.markdown("""
<div class="hero">
    <h1>ClearAir Campus</h1>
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
            list(LOCATIONS.keys()),
        )

    with col2:
        activity = st.selectbox(
            "Select Activity",
            ACTIVITIES,
        )

    duration = st.selectbox(
        "Duration of outdoor activity",
        [1, 2, 3],
        index=1,
        format_func=lambda value: f"{value} hour(s)",
    )

    if st.button(
        "Analyse Outdoor Conditions",
        type="primary",
        use_container_width=True,
    ):
        try:
            with st.spinner("Retrieving forecast through AWS..."):

                df, metadata, best_windows = load_future_forecast(
                    location
                )

                st.session_state["air_data"] = df
                st.session_state["metadata"] = metadata
                st.session_state["best_windows"] = best_windows
                st.session_state["location"] = location
                st.session_state["activity"] = activity

        except Exception as error:
            st.error(f"Unable to retrieve forecast: {error}")

    if "air_data" in st.session_state:

        df = st.session_state["air_data"]
        metadata = st.session_state["metadata"]
        best_windows = st.session_state["best_windows"]

        if (
            st.session_state["location"] != location
            or st.session_state["activity"] != activity
        ):
            st.info(
                "Your selection has changed. Click Analyse Outdoor "
                "Conditions to retrieve the corresponding forecast."
            )
            st.stop()

        if df.empty:
            st.warning("No upcoming forecast records are available.")
            st.stop()

        st.divider()
        st.subheader(f"Environmental Forecast — {location}")
        st.caption(f"Selected activity: {activity}")

        first = df.iloc[0]

        st.caption(
            "Next available forecast hour: "
            + first["time"].strftime("%d %b %Y, %I:%M %p")
            + " IST"
        )

        st.subheader("Environmental Indicators")
        show_forecast_metrics(df)

        st.info(
            "These indicators represent the next available forecast "
            "hour. They are model-based estimates, not live "
            "monitoring-station measurements."
        )

        st.divider()
        st.subheader("Recommended Forecast Windows")

        matching_windows = [
            item for item in best_windows
            if item.get("window_hours") == duration
        ]

        if not matching_windows:
            st.warning(
                f"No upcoming {duration}-hour recommendation "
                "was returned by the AWS backend."
            )
        else:
            st.dataframe(
                prepare_recommendations(matching_windows),
                use_container_width=True,
                hide_index=True,
            )

        st.divider()
        st.subheader("Hourly European AQI Forecast")

        if available_columns(df, ["european_aqi"]):
            fig = px.line(
                df,
                x="time",
                y="european_aqi",
                markers=True,
                title="European AQI over the forecast period",
                labels={
                    "time": "Forecast Time",
                    "european_aqi": "European AQI",
                },
            )

            st.plotly_chart(
                style_chart(fig),
                use_container_width=True,
            )

        st.subheader("Particulate Matter Forecast")

        pm_columns = available_columns(df, ["pm2_5", "pm10"])

        if pm_columns:
            fig = px.line(
                df,
                x="time",
                y=pm_columns,
                title="PM2.5 vs PM10",
            )

            st.plotly_chart(
                style_chart(fig),
                use_container_width=True,
            )

        st.subheader("Other Pollutants")

        gas_columns = available_columns(
            df,
            ["nitrogen_dioxide", "ozone"],
        )

        if gas_columns:
            fig = px.line(
                df,
                x="time",
                y=gas_columns,
                title="Nitrogen Dioxide and Ozone Forecast",
            )

            st.plotly_chart(
                style_chart(fig),
                use_container_width=True,
            )

        st.subheader("Hourly Forecast Records")

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
        )

        st.divider()
        show_data_transparency(metadata, len(df))


# =====================================================
# SMART LOCATION PLANNER
# =====================================================

elif page == "Smart Location Planner":

    st.subheader("Smart Location Planner")

    st.write(
        "Find comparatively lower-pollution forecast windows "
        "for your planned outdoor activity."
    )

    col1, col2 = st.columns(2)

    with col1:
        planner_location = st.selectbox(
            "Select location",
            list(LOCATIONS.keys()),
            key="planner_location",
        )

    with col2:
        planner_activity = st.selectbox(
            "Select activity",
            ACTIVITIES,
            key="planner_activity",
        )

    st.selectbox(
        "Activity duration",
        [2],
        format_func=lambda value: f"{value} hours",
        key="planner_duration",
    )

    if st.button(
        "Find Best Time",
        type="primary",
        use_container_width=True,
    ):
        try:
            with st.spinner(
                "Finding suitable forecast windows through AWS..."
            ):
                planner_df, planner_metadata, planner_windows = (
                    load_future_forecast(planner_location)
                )

                st.session_state["planner_data"] = planner_df
                st.session_state["planner_metadata"] = planner_metadata
                st.session_state["planner_windows"] = planner_windows
                st.session_state["planner_last_location"] = planner_location
                st.session_state["planner_last_activity"] = planner_activity

        except Exception as error:
            st.error(f"Unable to retrieve recommendations: {error}")

    if "planner_windows" in st.session_state:

        if (
            st.session_state.get("planner_last_location")
            != planner_location
            or st.session_state.get("planner_last_activity")
            != planner_activity
        ):
            st.info(
                "Your selection has changed. Click Find Best Time "
                "to retrieve updated recommendations."
            )

        else:
            planner_df = st.session_state["planner_data"]
            planner_windows = st.session_state["planner_windows"]

            if planner_df.empty:
                st.warning("No upcoming forecast data is available.")

            else:
                st.divider()
                st.subheader("Forecast Overview")
                show_forecast_metrics(planner_df)

                valid_windows = get_valid_recommendations(
                    planner_windows,
                    RECOMMENDATION_DURATION,
                )

                st.divider()
                st.subheader("Recommended Time Windows")

                if valid_windows:
                    st.dataframe(
                        prepare_recommendations(valid_windows),
                        use_container_width=True,
                        hide_index=True,
                    )

                    st.caption(
                        "These are comparative forecast rankings, "
                        "not guarantees of safety."
                    )

                else:
                    st.warning(
                        "No upcoming two-hour recommendation windows "
                        "are currently available."
                    )


# =====================================================
# CAMPUS ADMIN
# =====================================================

elif page == "Campus Admin":

    st.subheader("Campus Environmental Overview")

    st.write(
        "Monitor regional air-quality forecasts, review "
        "activity recommendations and identify upcoming "
        "environmental alerts."
    )

    st.info(
        "Campus Mode currently uses city-level forecast data as "
        "a regional proxy. It does not represent measurements "
        "taken directly inside your campus."
    )

    # -------------------------------------------------
    # CAMPUS CONFIGURATION
    # -------------------------------------------------

    st.subheader("Campus Configuration")

    campus_name = st.text_input(
        "Campus / Institution Name",
        value=st.session_state.get("campus_name", "My Campus"),
        key="campus_name_input",
    )

    campus_col1, campus_col2 = st.columns(2)

    with campus_col1:
        campus_city = st.selectbox(
            "Campus City",
            list(LOCATIONS.keys()),
            index=list(LOCATIONS.keys()).index(
                st.session_state.get("campus_city", "Gurugram")
            ),
            key="campus_city_input",
        )

    with campus_col2:
        campus_type = st.selectbox(
            "Institution Type",
            ["College / University", "School"],
            key="campus_type_input",
        )

    campus_activities = st.multiselect(
        "Activities conducted on campus",
        ACTIVITIES,
        default=st.session_state.get(
            "campus_activities",
            ["Walking", "Sports", "Outdoor Classes"],
        ),
        key="campus_activities_input",
    )

    st.caption(
        "Campus configuration is stored for this application "
        "session only."
    )

    # -------------------------------------------------
    # REFRESH FORECAST
    # -------------------------------------------------

    if st.button(
        "Refresh Campus Forecast",
        type="primary",
        use_container_width=True,
    ):

        if not campus_name.strip():
            st.error("Please enter your campus name.")

        else:
            try:
                with st.spinner(
                    "Retrieving campus forecast through AWS..."
                ):
                    campus_df, campus_metadata, campus_windows = (
                        load_future_forecast(campus_city)
                    )

                    campus_alerts = detect_smart_alerts(
                        campus_df,
                        campus_activities,
                    )

                    st.session_state["campus_name"] = campus_name.strip()
                    st.session_state["campus_city"] = campus_city
                    st.session_state["campus_type"] = campus_type
                    st.session_state["campus_activities"] = campus_activities

                    st.session_state["campus_forecast"] = campus_df
                    st.session_state["campus_metadata"] = campus_metadata
                    st.session_state["campus_windows"] = campus_windows
                    st.session_state["campus_alerts"] = campus_alerts

            except Exception as error:
                st.error(
                    f"Unable to retrieve campus forecast: {error}"
                )

    # -------------------------------------------------
    # DISPLAY CAMPUS DATA
    # -------------------------------------------------

    if "campus_forecast" in st.session_state:

        campus_df = st.session_state["campus_forecast"]
        campus_metadata = st.session_state["campus_metadata"]
        campus_windows = st.session_state["campus_windows"]
        campus_alerts = st.session_state.get("campus_alerts", [])

        st.divider()

        st.subheader(
            f"Campus Status — "
            f"{st.session_state.get('campus_name', campus_name)}"
        )

        st.caption(
            f"Regional forecast location: "
            f"{st.session_state.get('campus_city', campus_city)}"
        )

        if campus_df.empty:
            st.warning(
                "No upcoming forecast records are currently available."
            )

        else:
            first = campus_df.iloc[0]
            campus_aqi = first["european_aqi"]

            status, guidance = get_campus_status(campus_aqi)

            st.markdown(
                f"""
                <div class="status-panel">
                    <h3>{status}</h3>
                    <p>{guidance}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.caption(
                "Status is based on the next available forecast "
                "hour and European AQI. It is an operational "
                "forecast indicator, not a medical assessment."
            )

            st.subheader("Environmental Indicators")
            show_forecast_metrics(campus_df)

            # -------------------------------------------------
            # ACTION RECOMMENDATION ENGINE
            # -------------------------------------------------

            st.divider()

            st.subheader("Campus Action Recommendation Engine")

            configured_activities = st.session_state.get(
                "campus_activities",
                [],
            )

            if not configured_activities:
                st.warning(
                    "No campus activities have been selected."
                )

            elif pd.isna(campus_aqi):
                st.warning(
                    "AQI data is unavailable. Activity recommendations "
                    "cannot be generated."
                )

            else:
                recommendations = generate_campus_recommendations(
                    configured_activities,
                    campus_aqi,
                )

                for recommendation in recommendations:

                    with st.container(border=True):

                        activity_col, priority_col = st.columns([3, 1])

                        with activity_col:
                            st.markdown(
                                f"### {recommendation['activity']}"
                            )

                        with priority_col:
                            st.caption("Priority")
                            st.write(recommendation["priority"])

                        st.markdown(
                            f"**Suggested action:** "
                            f"{recommendation['action']}"
                        )

                        st.write(recommendation["reason"])

            st.divider()

            # -------------------------------------------------
            # SMART ALERTS
            # -------------------------------------------------

            show_smart_alerts(campus_alerts)

            st.caption(
                "In-app alerts are generated when the campus forecast is "
                "refreshed. Email alerts are sent only when an administrator "
                "manually triggers them below."
            )

            
            st.subheader("Email Alert to Campus Administrator")

            st.write(
                "Send an email when the AWS backend finds forecast hours "
                "at or above its configured European AQI threshold."
            )

            st.caption(
                "The threshold is configured in AWS Lambda through "
                "AQI_ALERT_THRESHOLD. The current default is 60."
            )

            if st.button(
                "Send Smart Alert Email",
                type="primary",
                use_container_width=True,
                key="send_campus_alert_email",
            ):
                try:
                    with st.spinner(
                        "Checking the next 24 hours and sending email through Amazon SES..."
                    ):
                        email_result = send_alert_email_request(
                            st.session_state.get(
                                "campus_city",
                                campus_city,
                            )
                        )

                    alert_details = email_result.get("alert", {})

                    if alert_details.get("sent"):
                        st.success(
                            "Alert email successfully submitted to Amazon SES."
                        )

                        st.write(
                            f"**Location:** {email_result.get('city', campus_city)}"
                        )

                        st.write(
                            f"**Forecast hours meeting threshold:** "
                            f"{alert_details.get('alert_count', 'Unavailable')}"
                        )

                        st.write(
                            f"**Highest forecast AQI:** "
                            f"{alert_details.get('highest_forecast_aqi', 'Unavailable')}"
                        )

                        st.caption(
                            "Amazon SES accepted the email request. "
                            "Delivery can still depend on the recipient mail system."
                        )

                    else:
                        st.info(
                            alert_details.get(
                                "message",
                                "No forecast hours exceeded the configured threshold. "
                                "No email was sent.",
                            )
                        )

                except Exception as error:
                    st.error(
                        f"Unable to send the alert email: {error}"
                    )

            st.divider()


            # -------------------------------------------------
            # POLLUTANT CONTEXT
            # -------------------------------------------------

            st.subheader("Additional Pollutant Context")

            pollutant_details = get_pollutant_context(first)

            if pollutant_details:
                for detail in pollutant_details:
                    st.write(f"• {detail}")
            else:
                st.caption(
                    "Additional particulate matter values "
                    "are unavailable."
                )

            # -------------------------------------------------
            # RECOMMENDATION WINDOWS
            # -------------------------------------------------

            st.divider()

            st.subheader("Upcoming Forecast Window Context")

            valid_windows = get_valid_recommendations(
                campus_windows,
                RECOMMENDATION_DURATION,
            )

            if valid_windows:
                st.dataframe(
                    prepare_recommendations(valid_windows),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info(
                    "No upcoming two-hour recommendation windows "
                    "are currently available."
                )

            # -------------------------------------------------
            # FORECAST CHART
            # -------------------------------------------------

            st.divider()

            st.subheader("Upcoming Regional AQI Forecast")

            if available_columns(campus_df, ["european_aqi"]):

                fig = px.line(
                    campus_df,
                    x="time",
                    y="european_aqi",
                    markers=True,
                    title="Forecast European AQI",
                    labels={
                        "time": "Forecast Time",
                        "european_aqi": "European AQI",
                    },
                )

                st.plotly_chart(
                    style_chart(fig),
                    use_container_width=True,
                )

            st.subheader("Regional Forecast Records")

            st.dataframe(
                campus_df,
                use_container_width=True,
                hide_index=True,
            )

            st.divider()

            show_data_transparency(
                campus_metadata,
                len(campus_df),
            )


# =====================================================
# COMPARE LOCATIONS
# =====================================================

elif page == "Compare Locations":

    st.subheader("Compare Locations")

    st.write(
        "Compare the next available forecast across "
        "Gurugram, Delhi, Noida and Faridabad."
    )

    if st.button(
        "Compare All Locations",
        type="primary",
        use_container_width=True,
    ):

        comparison_rows = []
        progress = st.progress(0)

        for index, city in enumerate(LOCATIONS):

            try:
                city_df, city_metadata, _ = load_future_forecast(city)

                if city_df.empty:
                    st.warning(
                        f"No upcoming forecast available for {city}."
                    )

                else:
                    next_hour = city_df.iloc[0]

                    comparison_rows.append({
                        "Location": city,
                        "Forecast Time": next_hour["time"],
                        "European AQI": next_hour["european_aqi"],
                        "PM2.5 (µg/m³)": next_hour["pm2_5"],
                        "PM10 (µg/m³)": next_hour["pm10"],
                    })

            except Exception as error:
                st.warning(f"Could not retrieve {city}: {error}")

            progress.progress((index + 1) / len(LOCATIONS))

        if comparison_rows:
            st.session_state["comparison_data"] = pd.DataFrame(
                comparison_rows
            )
        else:
            st.error("No comparison data could be retrieved.")

    if "comparison_data" in st.session_state:

        comparison_df = st.session_state["comparison_data"]

        st.subheader("Location Comparison")

        st.dataframe(
            comparison_df,
            use_container_width=True,
            hide_index=True,
        )

        if comparison_df["European AQI"].notna().any():

            fig = px.bar(
                comparison_df,
                x="Location",
                y="European AQI",
                color="Location",
                title="Next Forecast Hour — European AQI Comparison",
            )

            st.plotly_chart(
                style_chart(fig),
                use_container_width=True,
            )

            st.caption(
                "Lower forecast AQI indicates comparatively lower "
                "forecast pollution among the locations shown. "
                "It does not establish that a location is safe "
                "for outdoor activity."
            )


# =====================================================
# HOW IT WORKS
# =====================================================

elif page == "How It Works":

    st.subheader("How ClearAir Works")

    st.markdown("""
    1. **Select a location:** Choose Gurugram, Delhi, Noida or Faridabad.
    2. **Choose an activity:** Select the outdoor activity you are planning.
    3. **Request a forecast:** The Streamlit application sends a request
       to ClearAir through Amazon API Gateway.
    4. **AWS Lambda processing:** Lambda retrieves hourly environmental
       forecasts from Open-Meteo and processes the response.
    5. **Analyse forecast windows:** Lambda identifies consecutive
       periods with comparatively lower average European AQI.
    6. **Explore results:** ClearAir displays indicators, charts,
       location comparisons and recommended windows.
    7. **Campus action engine:** Administrators receive activity-specific
       operational suggestions.
    8. **Smart alerts:** The application detects high pollution,
       deteriorating conditions and activities requiring review.
    """)

    st.info(
        "The system currently uses model-based forecasts. "
        "It does not claim to provide live monitoring-station readings."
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
    multi-location comparison, forecast-window analysis,
    campus monitoring, activity-specific recommendations
    and forecast-based smart alerts.

    Its cloud backend uses Amazon API Gateway and AWS Lambda
    to retrieve and process forecast data from Open-Meteo.
    """)

    st.subheader("Technology Stack")

    st.markdown("""
    - **Frontend:** Streamlit
    - **Cloud API:** Amazon API Gateway
    - **Backend Processing:** AWS Lambda
    - **Environmental Data:** Open-Meteo Air Quality API
    - **Data Processing:** Python and Pandas
    - **Visualisation:** Plotly
    - **Recommendation Engine:** Python rule-based engine
    - **Smart Alerts:** Forecast-based alert detection
    """)


# =====================================================
# FOOTER
# =====================================================

st.divider()

st.caption(
    "ClearAir Campus | Winter Hacks 2026 | "
    "Environmental Intelligence"
)