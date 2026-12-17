
import pandas as pd


POLLUTANT_COLUMNS = [
    "european_aqi",
    "pm2_5",
    "pm10",
    "nitrogen_dioxide",
    "ozone",
]

# Higher weights are assigned to AQI and fine particulate matter.
WEIGHTS = {
    "european_aqi": 0.50,
    "pm2_5": 0.25,
    "pm10": 0.10,
    "nitrogen_dioxide": 0.10,
    "ozone": 0.05,
}


def calculate_air_quality_score(df):
    """
    Calculate a relative pollution score for each forecast hour.
    Lower scores indicate comparatively better forecast conditions.

    This is a project-specific ranking score, not a medical
    assessment or an official air-quality index.
    """

    result = df.copy()

    available = [
        col for col in POLLUTANT_COLUMNS
        if col in result.columns
    ]

    if not available:
        raise ValueError("No supported pollutant columns found.")

    # Normalize each pollutant within the available forecast.
    # This makes the score useful for comparing hours and locations.
    normalized = pd.DataFrame(index=result.index)

    for col in available:
        values = pd.to_numeric(result[col], errors="coerce")
        minimum = values.min()
        maximum = values.max()

        if pd.isna(minimum) or pd.isna(maximum):
            normalized[col] = 0.5
        elif maximum == minimum:
            normalized[col] = 0.0
        else:
            normalized[col] = (
                (values - minimum) / (maximum - minimum)
            )

    active_weights = {
        col: WEIGHTS[col]
        for col in available
    }

    total_weight = sum(active_weights.values())

    # Weighted relative pollution score (0–100).
    result["pollution_score"] = sum(
        normalized[col] * active_weights[col]
        for col in available
    ) / total_weight * 100

    return result


def find_best_windows(df, window_hours=2, top_n=5):
    """
    Find the comparatively better consecutive forecast windows.

    A window is ranked using its average pollution score.
    Lower scores are better relative to the supplied forecast.
    """

    if df is None or df.empty:
        return pd.DataFrame()

    if window_hours < 1:
        raise ValueError("window_hours must be at least 1.")

    scored = calculate_air_quality_score(df)

    if "time" in scored.columns:
        scored["time"] = pd.to_datetime(scored["time"])
        scored = scored.sort_values("time").reset_index(drop=True)
    else:
        scored = scored.sort_index().reset_index(drop=True)

    windows = []

    for start in range(len(scored) - window_hours + 1):
        window = scored.iloc[start:start + window_hours]

        # Require consecutive hourly records.
        if "time" in window.columns and window_hours > 1:
            differences = window["time"].diff().dropna()
            if not differences.eq(pd.Timedelta(hours=1)).all():
                continue

        average_score = window["pollution_score"].mean()

        record = {
            "start_time": (
                window.iloc[0]["time"]
                if "time" in window.columns
                else start
            ),
            "end_time": (
                window.iloc[-1]["time"]
                if "time" in window.columns
                else start + window_hours - 1
            ),
            "pollution_score": round(average_score, 2),
            "avg_european_aqi": (
                round(window["european_aqi"].mean(), 1)
                if "european_aqi" in window.columns
                else None
            ),
            "avg_pm2_5": (
                round(window["pm2_5"].mean(), 1)
                if "pm2_5" in window.columns
                else None
            ),
            "avg_pm10": (
                round(window["pm10"].mean(), 1)
                if "pm10" in window.columns
                else None
            ),
        }

        windows.append(record)

    if not windows:
        return pd.DataFrame()

    recommendations = pd.DataFrame(windows)

    return (
        recommendations
        .sort_values("pollution_score")
        .head(top_n)
        .reset_index(drop=True)
    )


def get_air_quality_category(aqi):
    """
    Categorize the European AQI forecast.
    These labels refer to the European AQI scale.
    """

    if pd.isna(aqi):
        return "Unavailable"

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
