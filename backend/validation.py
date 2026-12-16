"""Validation helpers for geographic query inputs."""

from __future__ import annotations

import math
from collections.abc import Mapping


def validate_bbox(bbox: Mapping[str, float]) -> None:
    required = ("lat_min", "lat_max", "lon_min", "lon_max")
    missing = [key for key in required if key not in bbox]
    if missing:
        raise ValueError("Missing bbox fields: " + ", ".join(missing))

    values = {}
    for key in required:
        try:
            value = float(bbox[key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} must be a finite number") from exc
        if not math.isfinite(value):
            raise ValueError(f"{key} must be a finite number")
        values[key] = value

    if not -90 <= values["lat_min"] <= 90:
        raise ValueError("lat_min must be between -90 and 90")
    if not -90 <= values["lat_max"] <= 90:
        raise ValueError("lat_max must be between -90 and 90")
    if not -180 <= values["lon_min"] <= 180:
        raise ValueError("lon_min must be between -180 and 180")
    if not -180 <= values["lon_max"] <= 180:
        raise ValueError("lon_max must be between -180 and 180")
    if values["lat_min"] >= values["lat_max"]:
        raise ValueError("lat_min must be smaller than lat_max")
    if values["lon_min"] >= values["lon_max"]:
        raise ValueError("lon_min must be smaller than lon_max")


def validate_coordinates(latitude: float, longitude: float) -> None:
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("latitude must be finite and between -90 and 90")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("longitude must be finite and between -180 and 180")
