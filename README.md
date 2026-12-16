# ORCA

ORCA (Ocean Reasoning & Coastal Advisor) is a FastAPI application that serves a
static dashboard and analyzes a geographic bounding box using local marine
datasets. A LangGraph workflow runs regional SST statistics, an SST trend
outlook, chlorophyll screening, and a final advisory.

## Architecture

- `backend/main.py` exposes the HTTP API and serves `frontend/`.
- `backend/graph.py` orchestrates specialist steps and records an agent trace.
- `backend/inference.py` normalizes specialist results and builds the advisory.
- `tools/sst_engine.py` calculates regional NOAA OISST statistics.
- `tools/sst_forecast.py` derives a short-term linear trend outlook from local
  NOAA OISST observations.
- `bio_tools.py` calculates chlorophyll statistics and a screening-level bloom
  risk from a local NetCDF dataset.
- `frontend/` contains the dashboard, styles, and browser application.

## Requirements and data

Use Python 3.10 or newer. Install the Python dependencies from the repository
root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The application needs two local NetCDF datasets:

- SST: `data\regional_oisst.nc`. Refresh it with
  `python download_data.py`; the script requests the latest 30-day regional
  NOAA OISST window and replaces the existing file only after validation.
- Chlorophyll: `data\india_chlorophyll.nc` or `india_chlorophyll.nc`. Supply a
  compatible regional chlorophyll file with latitude, longitude, and a
  chlorophyll data variable. The application does not download this dataset.

NetCDF datasets are intentionally excluded from version control. If either
dataset is absent or unreadable, the related specialist returns an explicit
unavailable status; the dashboard displays missing values rather than
substituting synthetic observations.

Optionally, set `GEMINI_API_KEY` in a local `.env` file to enable generated
advisory text. Without the key, ORCA uses its deterministic advisory. Keep
credentials out of source control.

Set `WINDY_API_KEY` in the local `.env` file to enable Windy weather data. The
backend loads it through `backend/config.py` and sends it only in server-side
requests; do not expose it in browser code. Weather requests use the Windy
Point Forecast API with a 10-second timeout and up to three retries after the
initial attempt. If the key is missing or Windy is unavailable, weather
endpoints return an explicit service error.

## Run

Start the application from the repository root:

```powershell
python -m uvicorn backend.main:app --reload
```

Open <http://127.0.0.1:8000/>. The API documentation is at
<http://127.0.0.1:8000/docs>.

### API

`POST /api/chat` accepts a question and a geographic bounding box:

```json
{
  "query": "What are the SST and chlorophyll conditions near Goa?",
  "bbox": {
    "lat_min": 10,
    "lat_max": 20,
    "lon_min": 72,
    "lon_max": 82
  }
}
```

The response contains the advisory, individual specialist results, requested
capabilities, data sources, and agent trace. Invalid input returns HTTP 422;
unexpected request failures return HTTP 500. `GET /api/health` reports API
process health, not the availability or freshness of external data.

`GET /api/weather?lat=<latitude>&lon=<longitude>` returns current model
conditions and daily forecast data from Windy. `GET /api/weather/current` uses
the same Windy forecast and returns its earliest available timestep as current
conditions; it is a model forecast, not a real-time observation. Windy forecast
timestamps are returned in UTC. Geocoding continues to use Open-Meteo.

The map includes a Windy interactive forecast embed and a Leaflet basemap with
the selected location named on its marker. The Windy embed does not receive the
server-side API key. Gridded ocean raster overlays are not included. The
dashboard reports evidence coverage rather than a composite marine-health score
because the available data does not support a validated score. Weather and risk
charts display provider forecasts or current screening levels, not
observational time series.

## Tests and checks

Run the offline unit tests with the standard library:

```powershell
python -m unittest discover -s tests -v
```

The existing `test_graph.py` and `test_api.py` scripts are manual integration
checks and require the application server and local datasets to be available.

## Data and advisory limitations

- SST outlooks are linear extrapolations of recent regional observations, not
  operational ocean forecasts.
- Chlorophyll thresholds are screening indicators, not confirmation of a
  harmful algal bloom.
- Operational decisions should use official INCOIS and other authoritative
  marine advisories.
- The interface depends on third-party map tiles, fonts, and chart/map libraries
  loaded from public CDNs.
