
import requests
import pandas as pd

API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# Coordinates for our first test location: Gurugram
LOCATIONS = {
    "Gurugram": {
        "latitude": 28.4595,
        "longitude": 77.0266
    },
    "Delhi": {
        "latitude": 28.6139,
        "longitude": 77.2090
    },
    "Noida": {
        "latitude": 28.5355,
        "longitude": 77.3910
    },
    "Faridabad": {
        "latitude": 28.4089,
        "longitude": 77.3178
    }
}


def fetch_air_quality(latitude, longitude):
    """
    Fetch hourly model-based air-quality forecasts.
    Returns a Pandas DataFrame and metadata.
    """

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": (
            "european_aqi,"
            "pm2_5,"
            "pm10,"
            "nitrogen_dioxide,"
            "ozone"
        ),
        "forecast_days": 3,
        "timezone": "Asia/Kolkata"
    }

    try:
        response = requests.get(
            API_URL,
            params=params,
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        if "hourly" not in data:
            raise ValueError("Hourly forecast data is missing.")

        hourly = data["hourly"]

        df = pd.DataFrame(hourly)

        if df.empty:
            raise ValueError("No forecast records received.")

        df["time"] = pd.to_datetime(df["time"])

        metadata = {
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "timezone": data.get("timezone"),
            "source": "Open-Meteo Air Quality API",
            "data_type": "Model-based hourly forecast"
        }

        return df, metadata

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"Unable to retrieve air-quality data: {error}"
        ) from error

    except (KeyError, ValueError) as error:
        raise RuntimeError(
            f"Invalid air-quality response: {error}"
        ) from error
