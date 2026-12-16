import logging
import os
import uuid
from pathlib import Path
from typing import Dict

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.graph import orca_graph
from backend.environment import search_locations
from backend.services.windy_client import (
    WindyAPIError,
    get_current_weather,
    get_forecast,
)
from backend.validation import validate_bbox, validate_coordinates
from bio_tools import DATA_PATH as CHLOROPHYLL_DATA_PATH
from tools.sst_engine import DATA_PATH as SST_DATA_PATH

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
logger = logging.getLogger(__name__)


# ============================================================
# FASTAPI APP
# ============================================================

app = FastAPI(
    title="ORCA - Ocean Reasoning & Coastal Advisor",
    description=(
        "Multi-agent marine advisory backend using "
        "NOAA OISST and Copernicus Marine chlorophyll data."
    ),
    version="1.0.0",
)


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# REQUEST MODEL
# ============================================================

class QueryPayload(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Natural-language marine question",
    )

    bbox: Dict[str, float] = Field(
        ...,
        description=(
            "Geographic bounding box containing "
            "lat_min, lat_max, lon_min and lon_max"
        ),
    )


# ============================================================
# HEALTH
# ============================================================

@app.get("/api")
def root():
    return {
        "status": "online",
        "project": "ORCA",
        "name": "Ocean Reasoning & Coastal Advisor",
        "version": "1.0.0",
    }


@app.get("/api/health")
def health():
    sst_status = "available" if SST_DATA_PATH.exists() else "missing"
    chl_status = "available" if CHLOROPHYLL_DATA_PATH.exists() else "missing"
    return {
        "status": "healthy" if sst_status == chl_status == "available" else "degraded",
        "service": "ORCA backend",
        "components": {
            "langgraph": "available",
            "sst_dataset": sst_status,
            "chlorophyll_dataset": chl_status,
            "marine_advisory": "available",
            "gemini_advisory": (
                "configured" if os.getenv("GEMINI_API_KEY") else "optional"
            ),
            "windy_weather": (
                "configured" if os.getenv("WINDY_API_KEY") else "missing"
            ),
        },
    }


@app.get("/api/geocode")
def geocode(q: str = Query(..., min_length=2, max_length=100)):
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(
            status_code=422,
            detail="Search query must contain at least two non-space characters.",
        )
    try:
        return {"status": "success", "results": search_locations(query)}
    except (requests.RequestException, ValueError) as exc:
        logger.exception("Location search failed")
        raise HTTPException(
            status_code=502,
            detail="Location search is temporarily unavailable.",
        ) from exc


@app.get("/api/weather")
def weather_forecast(
    lat: float = Query(...),
    lon: float = Query(...),
):
    try:
        validate_coordinates(lat, lon)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        return get_forecast(lat, lon)
    except WindyAPIError as exc:
        logger.warning("Weather forecast request failed: %s", str(exc))
        raise HTTPException(
            status_code=502,
            detail="Weather data is temporarily unavailable.",
        ) from exc


@app.get("/api/weather/current")
def current_weather(
    lat: float = Query(...),
    lon: float = Query(...),
):
    try:
        validate_coordinates(lat, lon)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        return get_current_weather(lat, lon)
    except WindyAPIError as exc:
        logger.warning("Current weather request failed: %s", str(exc))
        raise HTTPException(
            status_code=502,
            detail="Weather data is temporarily unavailable.",
        ) from exc


# ============================================================
# CHAT ENDPOINT
# ============================================================

@app.post("/api/chat")
async def chat(payload: QueryPayload):

    try:
        if not payload.query.strip():
            raise ValueError("query must not be blank")
        validate_bbox(payload.bbox)

        # A unique thread ID lets LangGraph's checkpointer
        # safely handle each request.
        thread_id = f"orca-{uuid.uuid4()}"

        result = await orca_graph.ainvoke(
            {
                "user_query": payload.query,
                "location_bbox": payload.bbox,
                "agent_trace": [],
            },
            config={
                "configurable": {
                    "thread_id": thread_id
                }
            },
        )

        advisory = result.get("advisory_output", "") or result.get(
            "deterministic_advisory",
            "",
        )

        return {
            "status": "success",

            # User question
            "query": payload.query,

            # Routing information
            "requested_agents": result.get(
                "requested_agents",
                [],
            ),

            "requested_capabilities": result.get(
                "requested_capabilities",
                [],
            ),

            # Final answer — frontend reads data.advisory as a string
            "advisory": advisory,

            "deterministic_advisory": result.get(
                "deterministic_advisory",
                "",
            ),

            "llm_output": result.get(
                "llm_output",
                "",
            ),

            # Specialist evidence
            "results": {
                "sst": result.get("sst_summary"),
                "sst_forecast": result.get(
                    "sst_forecast"
                ),
                "chlorophyll": result.get(
                    "chl_summary"
                ),
                "risk": result.get("risk_summary"),
            },
            "risk_summary": result.get("risk_summary"),

            # Backwards-compatible fields
            "sst_summary": result.get(
                "sst_summary"
            ),

            "sst_forecast": result.get(
                "sst_forecast"
            ),

            "chl_summary": result.get(
                "chl_summary"
            ),

            # Explainable agent execution
            "agent_trace": result.get(
                "agent_trace",
                [],
            ),

            # Data sources
            "sources": [
                "NOAA OISST",
                "Copernicus Marine",
            ],
        }

    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    except Exception as exc:
        logger.exception("Marine analysis request failed")
        raise HTTPException(
            status_code=500,
            detail="Marine analysis failed. Please retry.",
        ) from exc


if FRONTEND_DIR.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIR), html=True),
        name="frontend",
    )