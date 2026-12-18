
import requests
import pandas as pd
import streamlit as st

from datetime import datetime, timezone


# AWS API Gateway endpoint
API_URL = (
    "https://hxhw6nh85g.execute-api.ap-southeast-2.amazonaws.com"
    "/air-quality"
)


# Supported locations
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


POLLUTANTS = [
    "european_aqi",
    "pm2_5",
    "pm10",
    "nitrogen_dioxide",
    "ozone"
]


def get_city_from_coordinates(latitude, longitude):
    """Identify a supported city using its coordinates."""

    for city, coordinates in LOCATIONS.items():
        if (
            abs(coordinates["latitude"] - latitude) < 0.001
            and abs(coordinates["longitude"] - longitude) < 0.001
        ):
            return city

    raise ValueError("Unsupported location selected.")


def fetch_air_quality(latitude, longitude):
    """
    Fetch hourly air-quality forecasts through:

    Streamlit -> API Gateway -> AWS Lambda -> Open-Meteo

    Returns:
        DataFrame: Hourly forecast records.
        dict: Forecast source and reliability metadata.
    """

    city = get_city_from_coordinates(latitude, longitude)

    try:
        # Request forecast through AWS API Gateway
        api_response = requests.get(
            API_URL,
            params={"city": city},
            timeout=25
        )

        api_response.raise_for_status()

        data = api_response.json()

        if not isinstance(data, dict):
            raise ValueError("Unexpected API response format.")

        if data.get("error"):
            raise ValueError(data["error"])

        if data.get("city") != city:
            raise ValueError(
                "API returned data for an unexpected city."
            )

        # Support both top-level and nested forecast structures
        forecast = data.get("forecast", data)

        if not isinstance(forecast, dict):
            raise ValueError("Invalid forecast response.")

        hourly = forecast.get("hourly")

        if not isinstance(hourly, list) or not hourly:
            raise ValueError("Hourly forecast data is missing.")

        df = pd.DataFrame(hourly)

        if "time" not in df.columns:
            raise ValueError("Forecast timestamps are missing.")

        # Validate timestamps
        df["time"] = pd.to_datetime(
            df["time"],
            errors="coerce"
        )

        if df["time"].isna().any():
            raise ValueError("Invalid forecast timestamps found.")

        # Validate pollutant values
        for pollutant in POLLUTANTS:

            if pollutant not in df.columns:
                df[pollutant] = float("nan")

            df[pollutant] = pd.to_numeric(
                df[pollutant],
                errors="coerce"
            )

        if df[POLLUTANTS].notna().sum().sum() == 0:
            raise ValueError(
                "No valid pollutant data was received."
            )

        # Sort records chronologically
        df = (
            df.sort_values("time")
            .reset_index(drop=True)
        )

        # Calculate data completeness
        total_values = len(df) * len(POLLUTANTS)

        available_values = int(
            df[POLLUTANTS].notna().sum().sum()
        )

        completeness = (
            available_values / total_values * 100
            if total_values > 0
            else 0
        )

        # Provider coordinates
        returned_coordinates = forecast.get(
            "coordinates",
            data.get("coordinates", {})
        )

        metadata = {
            "city": city,

            "source": forecast.get(
                "source",
                data.get(
                    "source",
                    "Open-Meteo Air Quality API"
                )
            ),

            "data_type": forecast.get(
                "data_type",
                data.get(
                    "data_type",
                    "Model-based hourly forecast"
                )
            ),

            "retrieved_at_utc": data.get(
                "retrieved_at_utc",
                datetime.now(timezone.utc).isoformat()
            ),

            "timezone": forecast.get(
                "timezone",
                data.get("timezone")
            ),

            "requested_coordinates": {
                "latitude": latitude,
                "longitude": longitude
            },

            "provider_coordinates": returned_coordinates,

            "forecast_records": len(df),

            "data_completeness_percent": round(
                completeness,
                2
            )
        }

        # TEMPORARY DEBUGGING OUTPUT
        # Remove this block after verifying all four cities.
        with st.expander(
            f"Debug: Forecast metadata — {city}",
            expanded=False
        ):
            st.json(metadata)

            st.write("First 5 forecast records:")
            st.dataframe(
                df.head(),
                use_container_width=True
            )

        return df, metadata

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"Unable to retrieve forecast through AWS: {error}"
        ) from error

    except (ValueError, TypeError, KeyError) as error:
        raise RuntimeError(
            f"Invalid air-quality response: {error}"
        ) from error
