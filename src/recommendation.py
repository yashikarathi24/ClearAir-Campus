
import pandas as pd


def get_air_quality_category(aqi):
    """Return the European AQI category."""

    if aqi is None or pd.isna(aqi):
        return "Unavailable"

    aqi = float(aqi)

    if aqi < 0:
        return "Unavailable"
    elif aqi <= 20:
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


def prepare_recommendations(best_windows):
    """Convert Lambda's recommended windows into a display table."""

    if not best_windows:
        return pd.DataFrame()

    recommendations = pd.DataFrame(best_windows)

    column_mapping = {
        "start_time": "Start Time",
        "end_time": "End Time",
        "window_hours": "Duration (hours)",
        "average_european_aqi": "Average European AQI",
        "average_pm2_5": "Average PM2.5 (µg/m³)",
        "average_pm10": "Average PM10 (µg/m³)",
        "comparison_basis": "Comparison Basis",
    }

    recommendations = recommendations.rename(
        columns=column_mapping
    )

    for column in ["Start Time", "End Time"]:
        if column in recommendations.columns:
            recommendations[column] = pd.to_datetime(
                recommendations[column],
                errors="coerce",
            ).dt.strftime("%d %b, %I:%M %p")

    return recommendations


def prepare_forecast(df):
    """Validate and prepare forecast data for the dashboard."""

    if df is None or df.empty:
        return pd.DataFrame()

    result = df.copy()

    result["time"] = pd.to_datetime(
        result["time"],
        errors="coerce",
    )

    result = result.dropna(subset=["time"])

    pollutant_columns = [
        "european_aqi",
        "pm2_5",
        "pm10",
        "nitrogen_dioxide",
        "ozone",
    ]

    for column in pollutant_columns:
        if column not in result.columns:
            result[column] = float("nan")

        result[column] = pd.to_numeric(
            result[column],
            errors="coerce",
        )

    return (
        result.sort_values("time")
        .reset_index(drop=True)
    )


def display_value(value, decimals=1, suffix=""):
    """Format a numeric value without hiding missing data."""

    if value is None or pd.isna(value):
        return "Unavailable"

    return f"{float(value):.{decimals}f}{suffix}"
