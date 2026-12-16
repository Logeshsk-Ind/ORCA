"""Public geocoding integration."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import requests


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
REQUEST_TIMEOUT_SECONDS = 10


def _finite_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def search_locations(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Search worldwide place names using Open-Meteo's public geocoder."""
    response = requests.get(
        GEOCODING_URL,
        params={
            "name": query,
            "count": limit,
            "language": "en",
            "format": "json",
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()

    locations = []
    for item in payload.get("results", []):
        latitude = _finite_number(item.get("latitude"))
        longitude = _finite_number(item.get("longitude"))
        if latitude is None or longitude is None:
            continue
        locations.append(
            {
                "name": str(item.get("name") or "Unknown location"),
                "admin1": item.get("admin1"),
                "country": item.get("country"),
                "latitude": latitude,
                "longitude": longitude,
                "timezone": item.get("timezone"),
            }
        )
    return locations
