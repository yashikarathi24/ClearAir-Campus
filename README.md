# ClearAir Campus

**Environmental Intelligence for Smarter Outdoor Decisions**

ClearAir Campus is an environmental intelligence platform designed to help campus administrators and students make informed decisions about outdoor activities during periods of air pollution.

The platform combines hourly air-quality forecasts, multi-location comparisons, activity recommendations, campus-level monitoring and forecast-based smart alerts.

## Key Features

- **Air Quality Dashboard:** View forecast European AQI, PM2.5 and PM10 indicators alongside hourly visualisations.
- **Smart Location Planner:** Explore upcoming forecast windows and identify comparatively better periods for outdoor activities.
- **Campus Admin Dashboard:** Monitor regional environmental conditions and review campus-level operational considerations.
- **Action Recommendation Engine:** Generate practical suggestions based on forecast conditions and planned outdoor activities.
- **Smart Alerts:** Identify high-pollution periods and deteriorating forecast conditions.
- **Email Notifications:** Trigger email alerts for campus administrators when forecast AQI meets the configured threshold.
- **Location Comparison:** Compare forecast conditions across Gurugram, Delhi, Noida and Faridabad.
- **Data Transparency:** Display forecast sources, timestamps, coordinates and data completeness wherever available.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Streamlit |
| Backend API | Amazon API Gateway |
| Cloud Processing | AWS Lambda |
| Environmental Data | Open-Meteo Air Quality API |
| Data Processing | Python, Pandas |
| Visualisation | Plotly |
| HTTP Requests | Requests |

## Architecture

ClearAir Campus uses AWS services to retrieve and process environmental forecast data.

1. The Streamlit application sends a request to Amazon API Gateway.
2. API Gateway invokes the AWS Lambda backend.
3. Lambda retrieves hourly air-quality forecast data from Open-Meteo.
4. The backend processes the forecast and calculates relevant indicators and recommendation windows.
5. The application displays the results through dashboards, charts and operational recommendations.
6. The email-alert action uses the authenticated AWS backend and Amazon SES.

## Project Structure

```text
ClearAir-Campus/
│
├── app/
│   └── main.py
│
├── src/
│   ├── __init__.py
│   ├── air_quality.py
│   ├── alerts.py
│   └── recommendation.py
│
├── .env                  # Local environment variables (not committed)
├── .gitignore
├── README.md
└── requirements.txt
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/yashikarathi24/ClearAir-Campus
cd ClearAir-Campus
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
CLEARAIR_API_URL=YOUR_AWS_API_GATEWAY_ENDPOINT
ALERT_API_TOKEN=YOUR_ALERT_API_TOKEN
```

Use your own configured API endpoint and alert token. Never commit `.env` or expose secret values publicly.

The alert token must match the secret configured by the AWS backend.

### 5. Run the application

```bash
streamlit run app/main.py
```

## Environmental Data and Limitations

ClearAir Campus currently uses model-based hourly forecasts from the Open-Meteo Air Quality API.

These forecasts are not direct measurements from local ground-level monitoring stations. The campus dashboard uses regional forecast data as an environmental reference and should not be interpreted as a precise campus-level sensor measurement.

Recommendations and alerts are intended to support operational planning. They are not medical assessments or guarantees of safe outdoor conditions. Users should follow applicable local public-health guidance.

## AWS Integration

AWS is an integral part of the application's data-processing workflow:

- **Amazon API Gateway:** Provides the application-facing API endpoint.
- **AWS Lambda:** Retrieves and processes environmental forecast data.
- **Amazon SES:** Supports email notifications to campus administrators.

The email alert workflow uses an authenticated request to the AWS backend. The alert threshold is configurable through the Lambda environment variable `AQI_ALERT_THRESHOLD`.

## Future Scope

Potential extensions include:

- Integration with campus-level IoT air-quality sensors.
- More precise campus-specific environmental monitoring.
- Historical pollution analysis and trend tracking.
- Integration with campus scheduling systems.
- Automated notification workflows for different campus activities.

## Project

**ClearAir Campus — Winter Hacks 2026**

Built using Python, Streamlit and AWS cloud services.