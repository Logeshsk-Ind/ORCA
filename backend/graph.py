import logging
from typing import Any, Dict, List, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, StateGraph

from bio_tools import get_chlorophyll_bbox
from backend.inference import (
    build_risk_summary,
    capabilities_for_query,
    flatten_chl_summary,
    flatten_forecast,
    flatten_sst_summary,
    synthesize_advisory,
)
from tools.sst_engine import get_sst_timeseries
from tools.sst_forecast import get_sst_trend_forecast


logger = logging.getLogger(__name__)


class ORCAState(TypedDict, total=False):
    user_query: str
    location_bbox: Dict[str, float]
    requested_agents: List[str]
    requested_capabilities: List[str]
    agent_trace: List[Dict[str, Any]]
    sst_summary: Dict[str, Any]
    sst_forecast: Dict[str, Any]
    chl_summary: Dict[str, Any]
    deterministic_advisory: str
    advisory_output: str
    llm_output: str
    risk_summary: Dict[str, Any]


def add_trace(state: ORCAState, agent: str, status: str, progress: int) -> List[Dict[str, Any]]:
    trace = list(state.get("agent_trace", []))
    trace.append(
        {
            "agent": agent,
            "status": status,
            "progress": progress,
            "description": status,
        }
    )
    return trace


def bbox_values(state: ORCAState):
    bbox = state.get("location_bbox") or {
        "lat_min": 13.0,
        "lat_max": 17.0,
        "lon_min": 71.0,
        "lon_max": 75.0,
    }
    return (
        float(bbox.get("lat_min", 13.0)),
        float(bbox.get("lat_max", 17.0)),
        float(bbox.get("lon_min", 71.0)),
        float(bbox.get("lon_max", 75.0)),
    )


def router_node(state: ORCAState) -> ORCAState:
    new_state = dict(state)
    new_state["requested_agents"] = ["sst", "chlorophyll"]
    new_state["requested_capabilities"] = capabilities_for_query(
        str(state.get("user_query", ""))
    )
    new_state["agent_trace"] = add_trace(
        state,
        "Router Agent",
        "Parsed query and selected SST, forecast, and chlorophyll specialists.",
        20,
    )
    return new_state


def sst_specialist_node(state: ORCAState) -> ORCAState:
    min_lat, max_lat, min_lon, max_lon = bbox_values(state)
    try:
        result = get_sst_timeseries(min_lat, max_lat, min_lon, max_lon)
    except Exception as exc:
        logger.exception("SST specialist execution failed")
        result = {
            "status": "error",
            "message": f"SST retrieval failed: {exc}",
            "metrics": {},
        }

    new_state = dict(state)
    summary = flatten_sst_summary(result)
    new_state["sst_summary"] = summary
    new_state["agent_trace"] = add_trace(
        state,
        "SST Specialist",
        (
            "Retrieved regional NOAA OISST statistics."
            if summary.get("status") == "success"
            else f"SST retrieval unavailable: {summary.get('message', 'no data')}"
        ),
        45,
    )
    return new_state


def sst_forecast_node(state: ORCAState) -> ORCAState:
    min_lat, max_lat, min_lon, max_lon = bbox_values(state)
    try:
        result = get_sst_trend_forecast(min_lat, max_lat, min_lon, max_lon)
    except Exception as exc:
        logger.exception("SST forecast specialist execution failed")
        result = {
            "status": "error",
            "message": f"SST forecast failed: {exc}",
        }

    new_state = dict(state)
    forecast = flatten_forecast(result)
    new_state["sst_forecast"] = forecast
    new_state["agent_trace"] = add_trace(
        state,
        "SST Forecast Specialist",
        (
            "Fit a short-term SST trend outlook from recent observations."
            if forecast.get("status") == "success"
            else f"SST outlook unavailable: {forecast.get('error', forecast.get('message', 'no data'))}"
        ),
        65,
    )
    return new_state


def chl_specialist_node(state: ORCAState) -> ORCAState:
    min_lat, max_lat, min_lon, max_lon = bbox_values(state)
    try:
        result = get_chlorophyll_bbox(min_lat, max_lat, min_lon, max_lon)
    except Exception as exc:
        logger.exception("Chlorophyll specialist execution failed")
        result = {
            "status": "error",
            "message": f"Chlorophyll retrieval failed: {exc}",
            "chlor_a_mg_m3": None,
            "bloom_risk": "INDETERMINATE",
        }

    new_state = dict(state)
    summary = flatten_chl_summary(result)
    new_state["chl_summary"] = summary
    new_state["agent_trace"] = add_trace(
        state,
        "Chlorophyll Specialist",
        (
            "Screened Copernicus chlorophyll for bloom risk."
            if summary.get("status") == "success"
            else f"Chlorophyll screening unavailable: {summary.get('message', 'no data')}"
        ),
        80,
    )
    return new_state


def advisory_node(state: ORCAState) -> ORCAState:
    sst_summary = flatten_sst_summary(state.get("sst_summary", {}))
    sst_forecast = flatten_forecast(state.get("sst_forecast", {}))
    chl_summary = flatten_chl_summary(state.get("chl_summary", {}))
    risk_summary = build_risk_summary(sst_summary, chl_summary)
    outputs = synthesize_advisory(
        str(state.get("user_query", "")),
        sst_summary,
        sst_forecast,
        chl_summary,
    )

    new_state = dict(state)
    new_state["sst_summary"] = sst_summary
    new_state["sst_forecast"] = sst_forecast
    new_state["chl_summary"] = chl_summary
    new_state["advisory_output"] = outputs["advisory"]
    new_state["deterministic_advisory"] = outputs["deterministic_advisory"]
    new_state["llm_output"] = outputs["llm_output"]
    new_state["risk_summary"] = risk_summary
    new_state["agent_trace"] = add_trace(
        state,
        "Marine Advisory Agent",
        "Synthesized the operational assessment for the selected bbox.",
        100,
    )
    return new_state


builder = StateGraph(ORCAState)
builder.add_node("router", router_node)
builder.add_node("sst", sst_specialist_node)
builder.add_node("sst_forecast", sst_forecast_node)
builder.add_node("chlorophyll", chl_specialist_node)
builder.add_node("advisory", advisory_node)

builder.set_entry_point("router")
builder.add_edge("router", "sst")
builder.add_edge("sst", "sst_forecast")
builder.add_edge("sst_forecast", "chlorophyll")
builder.add_edge("chlorophyll", "advisory")
builder.add_edge("advisory", END)

memory = InMemorySaver()
orca_graph = builder.compile(checkpointer=memory)
