
import os
import requests
import pandas as pd
import streamlit as st

from dotenv import load_dotenv

load_dotenv(override=True)

CLEARAIR_API_URL = os.getenv("CLEARAIR_API_URL", "").strip()
ALERT_API_TOKEN = os.getenv("ALERT_API_TOKEN", "").strip()

LOCATIONS = {
    "Gurugram": {"latitude": 28.4595, "longitude": 77.0266},
    "Delhi": {"latitude": 28.6139, "longitude": 77.2090},
    "Noida": {"latitude": 28.5355, "longitude": 77.3910},
    "Faridabad": {"latitude": 28.4089, "longitude": 77.3178},
}

POLLUTANTS = [
    "european_aqi",
    "pm2_5",
    "pm10",
    "nitrogen_dioxide",
    "ozone",
]


def _get_api_url():
    if not CLEARAIR_API_URL:
        raise RuntimeError(
            "CLEARAIR_API_URL is missing from your .env file."
        )
    return CLEARAIR_API_URL


def fetch_city_air_quality(city):
    """Fetch one city's forecast through AWS API Gateway."""

    if city not in LOCATIONS:
        raise ValueError(f"Unsupported location: {city}")

    try:
        response = requests.get(
            _get_api_url(),
            params={"city": city},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()

    except requests.exceptions.Timeout as error:
        raise RuntimeError(
            "The AWS API request timed out. Please try again."
        ) from error

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"Unable to connect to the AWS API: {error}"
        ) from error

    except ValueError as error:
        raise RuntimeError(
            "The AWS API returned invalid JSON."
        ) from error

    if isinstance(payload, dict) and "body" in payload:
        body = payload["body"]

        if isinstance(body, str):
            try:
                payload = requests.models.complexjson.loads(body)
            except ValueError as error:
                raise RuntimeError(
                    "The API returned an invalid response body."
                ) from error

        elif isinstance(body, dict):
            payload = body

    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected AWS API response format.")

    if payload.get("error"):
        raise RuntimeError(payload["error"])

    forecast_section = payload.get("forecast", {})
    hourly_records = forecast_section.get("hourly", [])

    if not isinstance(hourly_records, list) or not hourly_records:
        raise RuntimeError(
            "The AWS API did not return hourly forecast records."
        )

    df = pd.DataFrame(hourly_records)

    if "time" not in df.columns:
        raise RuntimeError("Forecast timestamps are missing.")

    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    df = df.dropna(subset=["time"]).copy()

    for pollutant in POLLUTANTS:
        if pollutant not in df.columns:
            df[pollutant] = float("nan")

        df[pollutant] = pd.to_numeric(
            df[pollutant], errors="coerce"
        )

    df = df.sort_values("time").reset_index(drop=True)

    metadata = {
        "city": payload.get("city", city),
        "source": payload.get(
            "source", "Open-Meteo Air Quality API"
        ),
        "data_type": payload.get(
            "data_type", "Model-based hourly forecast"
        ),
        "retrieved_at_utc": payload.get("retrieved_at_utc"),
        "timezone": payload.get("timezone", "Asia/Kolkata"),
        "coordinates": payload.get(
            "coordinates", LOCATIONS[city]
        ),
        "forecast_records": payload.get(
            "forecast_records", len(df)
        ),
        "data_completeness_percent": payload.get(
            "data_completeness_percent"
        ),
        "units": payload.get("units", {}),
        "disclaimer": payload.get("disclaimer", ""),
    }

    best_windows = payload.get("best_windows", [])

    if not isinstance(best_windows, list):
        best_windows = []

    return df, metadata, best_windows


def send_alert_email_request(city):
    """
    Request an email alert through API Gateway.

    The secret token is sent only in the HTTP header,
    never as a URL query parameter.
    """

    if city not in LOCATIONS:
        raise ValueError(f"Unsupported location: {city}")

    if not ALERT_API_TOKEN:
        raise RuntimeError(
            "ALERT_API_TOKEN is missing from your .env file."
        )

    headers = {
        "x-clearair-alert-token": ALERT_API_TOKEN
    }

    try:
        response = requests.get(
            _get_api_url(),
            params={
                "city": city,
                "action": "send_alert",
            },
            headers=headers,
            timeout=45,
        )

        try:
            payload = response.json()
        except ValueError as error:
            raise RuntimeError(
                "AWS returned an invalid alert response."
            ) from error

        if response.status_code == 403:
            raise RuntimeError(
                "AWS rejected the alert token. Check that "
                "ALERT_API_TOKEN in your .env exactly matches "
                "the Lambda environment variable."
            )

        response.raise_for_status()

        if isinstance(payload, dict) and "body" in payload:
            body = payload["body"]

            if isinstance(body, str):
                payload = requests.models.complexjson.loads(body)
            elif isinstance(body, dict):
                payload = body

        if not isinstance(payload, dict):
            raise RuntimeError("Unexpected AWS alert response.")

        if payload.get("error"):
            raise RuntimeError(payload["error"])

        return payload

    except requests.exceptions.Timeout as error:
        raise RuntimeError(
            "The AWS alert request timed out."
        ) from error

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"AWS alert request failed: {error}"
        ) from error


@st.cache_data(ttl=600, show_spinner=False)
def load_city_air_quality(city):
    """Cache forecast results for 10 minutes."""
    return fetch_city_air_quality(city)