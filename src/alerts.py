
import pandas as pd

TIMEZONE = "Asia/Kolkata"

OUTDOOR_ACTIVITIES = [
    "Walking",
    "Running",
    "Cycling",
    "Sports",
    "Outdoor Classes",
]


def filter_upcoming_windows(best_windows):
    """Keep only valid future recommendation windows."""

    if not isinstance(best_windows, list):
        return []

    now = pd.Timestamp.now(tz=TIMEZONE).tz_localize(None)
    upcoming = []

    for window in best_windows:
        if not isinstance(window, dict):
            continue

        start = pd.to_datetime(
            window.get("start_time"), errors="coerce"
        )
        end = pd.to_datetime(
            window.get("end_time"), errors="coerce"
        )

        if pd.isna(start) or pd.isna(end):
            continue

        if start < now or end <= now:
            continue

        upcoming.append(window)

    return upcoming


def detect_smart_alerts(df, activities=None):
    """
    Generate consolidated alerts from upcoming hourly forecasts.

    1. Group consecutive hours above AQI 80 into pollution periods.
    2. Generate one separate campus activity-review alert.
    3. Detect significant deterioration in forecast AQI.

    These are operational forecast alerts, not medical assessments.
    """

    if df is None or df.empty:
        return []

    if not {"time", "european_aqi"}.issubset(df.columns):
        return []

    forecast = df.copy()

    forecast["time"] = pd.to_datetime(
        forecast["time"], errors="coerce"
    )
    forecast["european_aqi"] = pd.to_numeric(
        forecast["european_aqi"], errors="coerce"
    )

    forecast = forecast.dropna(
        subset=["time", "european_aqi"]
    ).sort_values("time")

    now = pd.Timestamp.now(tz=TIMEZONE).tz_localize(None)

    forecast = forecast[
        forecast["time"] > now
    ].reset_index(drop=True)

    if forecast.empty:
        return []

    outdoor_activities = list(dict.fromkeys(
        activity
        for activity in (activities or [])
        if activity in OUTDOOR_ACTIVITIES
    ))

    alerts = []

    # -------------------------------------------------
    # IDENTIFY HIGH-POLLUTION FORECAST PERIODS
    # -------------------------------------------------

    high_pollution = forecast[
        forecast["european_aqi"] > 80
    ].copy()

    events = []

    if not high_pollution.empty:

        current_event = [high_pollution.iloc[0]]

        for index in range(1, len(high_pollution)):

            previous = current_event[-1]
            current = high_pollution.iloc[index]

            time_gap = current["time"] - previous["time"]

            if time_gap <= pd.Timedelta(hours=1, minutes=1):
                current_event.append(current)
            else:
                events.append(current_event)
                current_event = [current]

        events.append(current_event)

    # -------------------------------------------------
    # GENERATE ONE ALERT PER POLLUTION PERIOD
    # -------------------------------------------------

    for event in events:

        event_df = pd.DataFrame(event)

        start_time = event_df["time"].min()
        end_time = event_df["time"].max()

        peak_aqi = float(
            event_df["european_aqi"].max()
        )

        if peak_aqi > 100:

            severity = "Critical"
            title = "Extremely high pollution forecast"

            message = (
                "Extremely high pollution is forecast during "
                "this period. Avoid scheduling strenuous outdoor "
                "activities, prioritise indoor alternatives and "
                "follow local public-health guidance."
            )

        else:

            severity = "Very High"
            title = "Very high pollution forecast"

            message = (
                "Very high pollution is forecast during this "
                "period. Prioritise indoor alternatives for "
                "outdoor activities."
            )

        period_text = (
            f" Forecast period: "
            f"{start_time.strftime('%d %b %Y, %I:%M %p')} to "
            f"{end_time.strftime('%d %b %Y, %I:%M %p')} IST. "
            f"Peak European AQI: {peak_aqi:.0f}."
        )

        alerts.append({
            "type": "Pollution period",
            "severity": severity,
            "title": title,
            "time": start_time,
            "start_time": start_time,
            "end_time": end_time,
            "aqi": peak_aqi,
            "message": message + period_text,
        })

    # -------------------------------------------------
    # ONE CONSOLIDATED CAMPUS ACTIVITY ALERT
    # -------------------------------------------------

    if events and outdoor_activities:

        first_affected_time = min(
            pd.DataFrame(event)["time"].min()
            for event in events
        )

        last_affected_time = max(
            pd.DataFrame(event)["time"].max()
            for event in events
        )

        overall_peak_aqi = float(
            high_pollution["european_aqi"].max()
        )

        activity_severity = (
            "Critical" if overall_peak_aqi > 100 else "High"
        )

        activity_message = (
            "Higher pollution is forecast during upcoming "
            "periods. Review these configured campus activities: "
            + ", ".join(outdoor_activities)
            + ". Consider indoor alternatives or rescheduling. "
            "Check the pollution-period alerts above for the "
            "affected forecast times."
        )

        alerts.append({
            "type": "Campus activity",
            "severity": activity_severity,
            "title": "Review scheduled outdoor activities",
            "time": first_affected_time,
            "start_time": first_affected_time,
            "end_time": last_affected_time,
            "aqi": overall_peak_aqi,
            "message": activity_message,
        })

    # -------------------------------------------------
    # DETERIORATING AIR QUALITY ALERT
    # -------------------------------------------------

    if len(forecast) >= 2:

        first_aqi = float(
            forecast.iloc[0]["european_aqi"]
        )

        last_aqi = float(
            forecast.iloc[-1]["european_aqi"]
        )

        increase = last_aqi - first_aqi

        if increase >= 15:

            alerts.append({
                "type": "Deteriorating conditions",
                "severity": "High",
                "title": "Air quality is forecast to worsen",
                "time": forecast.iloc[-1]["time"],
                "aqi": last_aqi,
                "message": (
                    f"European AQI is forecast to increase from "
                    f"{first_aqi:.0f} to {last_aqi:.0f} over the "
                    f"available forecast period. Monitor the "
                    f"changing environmental conditions."
                ),
            })

    # -------------------------------------------------
    # SORT ALERTS CHRONOLOGICALLY
    # -------------------------------------------------

    severity_order = {
        "Critical": 0,
        "Very High": 1,
        "High": 2,
        "Moderate": 3,
    }

    alerts.sort(
        key=lambda alert: (
            alert["time"],
            severity_order.get(alert["severity"], 4),
        )
    )

    return alerts