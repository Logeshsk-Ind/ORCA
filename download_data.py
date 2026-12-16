"""Download and validate a recent regional NOAA OISST NetCDF dataset."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import tempfile
from urllib.parse import quote
from urllib.request import urlopen

import xarray as xr


PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = PROJECT_ROOT / "data" / "regional_oisst.nc"
ERDDAP_ENDPOINT = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/"
    "ncdcOisst21Agg_LonPM180.nc"
)


def download_sst_dataset(output_path: Path = OUTPUT_PATH) -> Path:
    """Fetch the latest 30-day India-region SST window and validate it."""
    end_date = datetime.now(timezone.utc).date() - timedelta(days=2)
    start_date = end_date - timedelta(days=29)
    query = (
        f"sst[({start_date.isoformat()}T12:00:00Z):1:"
        f"({end_date.isoformat()}T12:00:00Z)]"
        "[(0.0):1:(0.0)]"
        "[(4.0):1:(25.0)]"
        "[(65.0):1:(95.0)]"
    )
    url = f"{ERDDAP_ENDPOINT}?{quote(query, safe=':,TZ-.')}"

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=output_path.parent,
            suffix=".nc",
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)

        with urlopen(url, timeout=120) as response, temp_path.open("wb") as target:
            shutil.copyfileobj(response, target)

        with xr.open_dataset(temp_path) as dataset:
            if "sst" not in dataset.data_vars:
                raise ValueError("Downloaded dataset does not contain an SST variable.")
            available_coordinates = set(dataset.coords) | set(dataset.dims)
            has_latitude = bool({"lat", "latitude"} & available_coordinates)
            has_longitude = bool({"lon", "longitude"} & available_coordinates)
            if (
                "time" not in available_coordinates
                or not has_latitude
                or not has_longitude
            ):
                raise ValueError(
                    "Downloaded SST dataset is missing time, latitude, or longitude dimensions."
                )
            if dataset.sizes.get("time", 0) == 0:
                raise ValueError("Downloaded SST dataset contains no observations.")

        os.replace(temp_path, output_path)
        temp_path = None
        return output_path
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    downloaded_path = download_sst_dataset()
    print(f"Validated NOAA OISST dataset saved to {downloaded_path}")
