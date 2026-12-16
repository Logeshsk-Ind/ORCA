"""Windy Point Forecast API client."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

from backend.config import WINDY_API_KEY

WINDY_FORECAST_URL = "https://api.windy.com/api/point-forecast/v2"
REQUEST_TIMEOUT_SECONDS = 10
MAX_RETRIES = 3
MAX_ATTEMPTS = MAX_RETRIES + 1

logger = logging.getLogger(__name__)


class WindyAPIError(RuntimeError):
    """Raised when Windy weather data cannot be fetched or normalized."""


def _finite_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _forecast_payload(latitude: float, longitude: float) -> Dict[str, Any]:
    if not WINDY_API_KEY:
        raise WindyAPIError("Windy API key is not configured.")

    request_body = {
        "lat": latitude,
        "lon": longitude,
        "model": "gfs",
        "parameters": [
            "temp",
            "rh",
            "precip",
            "wind",
            "windGust",
            "lclouds",
            "mclouds",
            "hclouds",
        ],
        "levels": ["surface"],
        "key": WINDY_API_KEY,
    }

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.post(
                WINDY_FORECAST_URL,
                json=request_body,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Windy response must be a JSON object.")
            if payload.get("error"):
                raise ValueError("Windy returned an API error response.")
            return payload
        except (requests.RequestException, ValueError) as exc:
            response = getattr(exc, "response", None)
            status_code = getattr(response, "status_code", None)
            logger.warning(
                "Windy API request failed (attempt %d/%d): %s (HTTP %s)",
                attempt,
                MAX_ATTEMPTS,
                type(exc).__name__,
                status_code if status_code is not None else "unavailable",
            )
            if (
                status_code is not None
                and 400 <= status_code < 500
                and status_code != 429
            ):
                break

    raise WindyAPIError(
        f"Windy API request failed after {attempt} attempt(s)."
    ) from None


def _weather_condition(
    precipitation: Optional[float],
    cloud_cover: Optional[float],
) -> str:
    if precipitation is not None and precipitation > 0:
        return "Rain"
    if cloud_cover is None:
        return "Conditions unavailable"
    if cloud_cover >= 85:
        return "Overcast"
    if cloud_cover >= 30:
        return "Partly cloudy"
    return "Clear"


def _value_at(
    payload: Dict[str, Any],
    field: str,
    index: int,
) -> Optional[float]:
    values = payload.get(field)
    if not isinstance(values, list) or index >= len(values):
        return None
    return _finite_number(values[index])


def _wind_direction(
    u_wind: Optional[float],
    v_wind: Optional[float],
) -> Optional[float]:
    if u_wind is None or v_wind is None:
        return None
    return (270 - math.degrees(math.atan2(v_wind, u_wind))) % 360


def _normalize_forecast(payload: Dict[str, Any]) -> Dict[str, Any]:
    timestamps = payload.get("ts")
    if not isinstance(timestamps, list) or not timestamps:
        raise WindyAPIError("Windy response did not include forecast timestamps.")

    entries: List[Dict[str, Any]] = []
    for index, timestamp in enumerate(timestamps):
        timestamp_value = _finite_number(timestamp)
        if timestamp_value is None:
            continue

        date_time = datetime.fromtimestamp(
            timestamp_value / 1000,
            tz=timezone.utc,
        )
        temperature = _value_at(payload, "temp-surface", index)
        humidity = _value_at(payload, "rh-surface", index)
        precipitation = _value_at(payload, "precip-surface", index)
        u_wind = _value_at(payload, "wind_u-surface", index)
        v_wind = _value_at(payload, "wind_v-surface", index)
        gust = _value_at(payload, "gust-surface", index)
        cloud_values = [
            value
            for value in (
                _value_at(payload, "lclouds-surface", index),
                _value_at(payload, "mclouds-surface", index),
                _value_at(payload, "hclouds-surface", index),
            )
            if value is not None
        ]
        cloud_cover = max(cloud_values) if cloud_values else None

        entries.append(
            {
                "datetime": date_time,
                "time": date_time.isoformat(),
                "temperature_c": temperature,
                "relative_humidity_pct": humidity,
                "precipitation_mm": precipitation,
                "wind_speed_kmh": (
                    math.hypot(u_wind, v_wind) * 3.6
                    if u_wind is not None and v_wind is not None
                    else None
                ),
                "wind_direction_deg": _wind_direction(u_wind, v_wind),
                "wind_gusts_kmh": gust * 3.6 if gust is not None else None,
                "cloud_cover_pct": cloud_cover,
                "condition": _weather_condition(precipitation, cloud_cover),
            }
        )

    if not entries:
        raise WindyAPIError("Windy response did not include valid forecast data.")

    current_entry = entries[0]
    current = {
        key: value
        for key, value in current_entry.items()
        if key != "datetime"
    }
    current["apparent_temperature_c"] = None
    current["rain_mm"] = current["precipitation_mm"]
    current["showers_mm"] = None

    daily_groups: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries:
        daily_groups.setdefault(entry["datetime"].date().isoformat(), []).append(entry)

    daily = []
    for date, day_entries in list(daily_groups.items())[:7]:
        temperatures = [
            entry["temperature_c"]
            for entry in day_entries
            if entry["temperature_c"] is not None
        ]
        precipitation_values = [
            entry["precipitation_mm"]
            for entry in day_entries
            if entry["precipitation_mm"] is not None
        ]
        cloud_values = [
            entry["cloud_cover_pct"]
            for entry in day_entries
            if entry["cloud_cover_pct"] is not None
        ]
        average_precipitation = (
            sum(precipitation_values) / len(precipitation_values)
            if precipitation_values
            else None
        )
        average_cloud_cover = (
            sum(cloud_values) / len(cloud_values) if cloud_values else None
        )
        daily.append(
            {
                "date": date,
                "condition": _weather_condition(
                    average_precipitation,
                    average_cloud_cover,
                ),
                "temperature_max_c": max(temperatures) if temperatures else None,
                "temperature_min_c": min(temperatures) if temperatures else None,
                "precipitation_probability_pct": None,
            }
        )

    return {
        "status": "success",
        "source": "Windy",
        "timezone": "UTC",
        "current": current,
        "daily": daily,
    }


def get_forecast(lat: float, lon: float) -> Dict[str, Any]:
    """Return structured current conditions and daily forecasts for a point."""
    try:
        return _normalize_forecast(_forecast_payload(lat, lon))
    except WindyAPIError:
        raise
    except (OverflowError, OSError, TypeError, ValueError) as exc:
        logger.warning(
            "Windy API response could not be normalized: %s",
            type(exc).__name__,
        )
        raise WindyAPIError("Windy API returned an invalid weather response.") from None


def get_current_weather(lat: float, lon: float) -> Dict[str, Any]:
    """Return the nearest available forecast timestep as current conditions."""
    forecast = get_forecast(lat, lon)
    return {
        "status": forecast["status"],
        "source": forecast["source"],
        "timezone": forecast["timezone"],
        "current": forecast["current"],
    }
