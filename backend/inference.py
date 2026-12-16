"""ORCA inference helpers: preprocess specialist output and format UI payloads."""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional


logger = logging.getLogger(__name__)


def _as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def extract_sst_celsius(sst_summary: Any) -> Optional[float]:
    sst = _as_dict(sst_summary)
    metrics = _as_dict(sst.get("metrics"))
    candidates = [
        sst.get("average_sst_celsius"),
        sst.get("mean"),
        sst.get("avg_sst"),
        sst.get("average"),
        metrics.get("average_sst_celsius"),
        sst.get("current_sst_celsius"),
    ]
    for value in candidates:
        try:
            if value is not None:
                number = float(value)
                if math.isfinite(number):
                    return round(number, 2)
        except (TypeError, ValueError):
            continue
    return None


def extract_chlorophyll(chl_summary: Any) -> Optional[float]:
    chl = _as_dict(chl_summary)
    candidates = [
        chl.get("chlor_a_mg_m3"),
        chl.get("mean"),
        chl.get("avg_chlorophyll"),
        chl.get("chlorophyll"),
    ]
    for value in candidates:
        try:
            if value is not None:
                number = float(value)
                if math.isfinite(number):
                    return round(number, 2)
        except (TypeError, ValueError):
            continue
    return None


def bloom_risk_label(chl_summary: Any, chlorophyll_value: Optional[float] = None) -> str:
    chl = _as_dict(chl_summary)
    existing = chl.get("bloom_risk")
    if isinstance(existing, str) and existing.strip():
        text = existing.strip()
        lowered = text.lower()
        if "high" in lowered:
            return "HIGH"
        if "elevat" in lowered:
            return "ELEVATED"
        if "nominal" in lowered or "normal" in lowered:
            return "NOMINAL"
        if "indeterminate" in lowered or "error" in lowered:
            return "INDETERMINATE"
        return text.upper()

    value = chlorophyll_value if chlorophyll_value is not None else extract_chlorophyll(chl)
    if value is None:
        return "INDETERMINATE"
    if value >= 5.0:
        return "HIGH"
    if value >= 2.0:
        return "ELEVATED"
    return "NOMINAL"


def build_risk_summary(
    sst_summary: Any,
    chl_summary: Any,
) -> Dict[str, Any]:
    """Combine available measurements into an explainable screening result."""
    sst = _as_dict(sst_summary)
    metrics = _as_dict(sst.get("metrics"))
    anomaly = sst.get("temperature_anomaly_celsius")
    if anomaly is None:
        anomaly = metrics.get("temperature_anomaly_celsius")

    indicators: Dict[str, Dict[str, str]] = {}
    anomaly_value = None
    try:
        anomaly_value = float(anomaly) if anomaly is not None else None
    except (TypeError, ValueError):
        pass
    if (
        anomaly_value is not None
        and math.isfinite(anomaly_value)
        and sst.get("status") != "error"
    ):
        if anomaly_value > 1.0:
            heat_level = "HIGH"
            heat_explanation = (
                f"Regional SST is {anomaly_value:.2f}°C above its dataset baseline "
                "(screening threshold: >1.0°C). This is a screening indicator, "
                "not a confirmed marine heatwave."
            )
        elif anomaly_value >= 0.5:
            heat_level = "MODERATE"
            heat_explanation = (
                f"Regional SST is {anomaly_value:.2f}°C above its dataset baseline "
                "(screening band: 0.5–1.0°C). This is a screening indicator, "
                "not a confirmed marine heatwave."
            )
        else:
            heat_level = "LOW"
            heat_explanation = (
                f"Regional SST anomaly is {anomaly_value:.2f}°C; no elevated "
                "heat-screening signal was detected. This is a screening "
                "indicator, not a confirmed marine heatwave assessment."
            )
        indicators["marine_heat_stress"] = {
            "level": heat_level,
            "explanation": heat_explanation,
        }
    else:
        indicators["marine_heat_stress"] = {
            "level": "INSUFFICIENT DATA",
            "explanation": "A valid SST anomaly was not available.",
        }

    chl = _as_dict(chl_summary)
    chlorophyll_value = extract_chlorophyll(chl)
    bloom_level = bloom_risk_label(chl, chlorophyll_value)
    if chlorophyll_value is not None and chl.get("status") != "error":
        if bloom_level == "HIGH":
            productivity_level = "HIGH"
            productivity_explanation = (
                f"Chlorophyll-a is {chlorophyll_value:.2f} mg/m³, above the "
                "project's high screening threshold (5.0 mg/m³). This is not "
                "a confirmed harmful algal bloom."
            )
        elif bloom_level == "ELEVATED":
            productivity_level = "MODERATE"
            productivity_explanation = (
                f"Chlorophyll-a is {chlorophyll_value:.2f} mg/m³, within the "
                "project's elevated screening band (2.0–5.0 mg/m³)."
            )
        else:
            productivity_level = "LOW"
            productivity_explanation = (
                f"Chlorophyll-a is {chlorophyll_value:.2f} mg/m³; the configured "
                "screening threshold does not indicate elevated concentration."
            )
        indicators["chlorophyll_screening"] = {
            "level": productivity_level,
            "explanation": productivity_explanation,
        }
    else:
        indicators["chlorophyll_screening"] = {
            "level": "INSUFFICIENT DATA",
            "explanation": "A valid regional chlorophyll measurement was not available.",
        }

    levels = [
        indicator["level"]
        for indicator in indicators.values()
        if indicator["level"] in {"LOW", "MODERATE", "HIGH"}
    ]
    if not levels:
        risk_level = "INSUFFICIENT DATA"
    else:
        risk_level = max(levels, key={"LOW": 0, "MODERATE": 1, "HIGH": 2}.get)

    coverage_count = len(levels)
    coverage = "complete" if coverage_count == len(indicators) else (
        "partial" if coverage_count else "none"
    )
    if risk_level == "HIGH":
        recommendations = [
            "Review official local marine and public-health advisories.",
            "Increase monitoring and seek direct observations before operational decisions.",
        ]
    elif risk_level == "MODERATE":
        recommendations = [
            "Increase monitoring and compare with the next available observation.",
            "Use official advisories for operational decisions.",
        ]
    elif risk_level == "LOW":
        recommendations = [
            "Continue routine monitoring; a low screening level does not confirm safety.",
        ]
    else:
        recommendations = [
            "Obtain valid SST anomaly and chlorophyll observations before assessing risk.",
        ]

    return {
        "status": "success" if coverage_count else "insufficient_data",
        "risk_level": risk_level,
        "coverage": coverage,
        "indicators": indicators,
        "recommendations": recommendations,
        "method_note": (
            "Project screening thresholds are heuristic indicators, not a calibrated "
            "ecological risk model or a confirmed harmful algal bloom diagnosis."
        ),
    }


def flatten_sst_summary(sst_summary: Any) -> Dict[str, Any]:
    sst = dict(_as_dict(sst_summary))
    metrics = dict(_as_dict(sst.get("metrics")))
    mean_sst = extract_sst_celsius(sst)

    if mean_sst is not None:
        metrics["average_sst_celsius"] = mean_sst
        sst["average_sst_celsius"] = mean_sst
        sst["mean"] = mean_sst
        sst["avg_sst"] = mean_sst

    sst["metrics"] = metrics
    if "status" not in sst:
        sst["status"] = "success" if mean_sst is not None else "error"
    return sst


def flatten_chl_summary(chl_summary: Any) -> Dict[str, Any]:
    chl = dict(_as_dict(chl_summary))
    chlor_a = extract_chlorophyll(chl)
    if chlor_a is not None:
        chl["chlor_a_mg_m3"] = chlor_a
        chl["mean"] = chlor_a
    chl["bloom_risk"] = bloom_risk_label(chl, chlor_a)
    if "status" not in chl:
        chl["status"] = "success" if chlor_a is not None else "error"
    return chl


def _series_point(item: Any) -> Optional[Dict[str, Any]]:
    point = _as_dict(item)
    date = point.get("date")
    sst = point.get("sst")
    if sst is None:
        sst = point.get("sst_celsius")
    try:
        sst_value = round(float(sst), 3) if sst is not None else None
    except (TypeError, ValueError):
        sst_value = None
    if date is None or sst_value is None:
        return None
    return {
        "date": str(date),
        "sst": sst_value,
        "sst_celsius": sst_value,
    }


def flatten_forecast(forecast_summary: Any) -> Dict[str, Any]:
    forecast = dict(_as_dict(forecast_summary))
    trend = _as_dict(forecast.get("trend"))
    outlook = _as_dict(forecast.get("outlook"))

    direction = (
        forecast.get("direction")
        or trend.get("direction")
        or forecast.get("forecast_trend")
        or "approximately stable"
    )
    change = forecast.get("change_over_outlook_celsius")
    if change is None:
        change = outlook.get("change_over_outlook_celsius")
    try:
        change_number = float(change) if change is not None else None
        change_value = (
            round(change_number, 3)
            if change_number is not None and math.isfinite(change_number)
            else None
        )
    except (TypeError, ValueError):
        change_value = None

    observed_source = forecast.get("observed") or forecast.get("observed_recent") or []
    forecast_source = forecast.get("forecast") or []
    if isinstance(forecast_source, dict):
        forecast_source = []

    observed = []
    for item in observed_source:
        point = _series_point(item)
        if point:
            observed.append(point)

    future = []
    for item in forecast_source:
        point = _series_point(item)
        if point:
            future.append(point)

    forecast["direction"] = str(direction)
    forecast["change_over_outlook_celsius"] = change_value
    forecast["observed"] = observed
    forecast["forecast"] = future
    forecast["observed_recent"] = observed
    if "status" not in forecast:
        forecast["status"] = "success" if observed or future else "error"
    return forecast


def capabilities_for_query(user_query: str) -> List[str]:
    query = str(user_query or "").lower()
    capabilities = ["sst_forecast", "combined_hab_screening"]
    if any(token in query for token in ("fish", "pfz", "fishing")):
        capabilities.append("potential_fishing_zone")
    return capabilities


def synthesize_advisory(
    user_query: str,
    sst_summary: Dict[str, Any],
    sst_forecast: Dict[str, Any],
    chl_summary: Dict[str, Any],
) -> Dict[str, str]:
    """Run the conversational model, then fall back to rule-based text."""
    llm_text = ""
    deterministic = ""

    try:
        from llm_advisor import generate_llm_advisory

        llm_result = generate_llm_advisory(
            user_query,
            sst_summary,
            sst_forecast,
            chl_summary,
        )
        if isinstance(llm_result, dict) and llm_result.get("status") == "success":
            llm_text = str(llm_result.get("output") or "").strip()
    except Exception:
        logger.warning("Primary LLM advisory failed; trying the fallback", exc_info=True)
        llm_text = ""

    if not llm_text:
        try:
            from bio_tools import generate_gemini_advisory

            gemini_result = generate_gemini_advisory(
                sst_summary=sst_summary,
                chlorophyll_summary=chl_summary,
                forecast_summary=sst_forecast,
            )
            if isinstance(gemini_result, dict) and gemini_result.get("status") == "success":
                llm_text = str(gemini_result.get("advisory") or "").strip()
        except Exception:
            logger.warning("Fallback Gemini advisory failed", exc_info=True)
            llm_text = ""

    try:
        from bio_tools import get_incois_advisory

        rule_result = get_incois_advisory(
            sst_summary=sst_summary,
            chlorophyll_summary=chl_summary,
            forecast_summary=sst_forecast,
        )
        if isinstance(rule_result, dict):
            deterministic = str(rule_result.get("advisory") or "").strip()
    except Exception:
        logger.exception("Deterministic advisory generation failed")
        deterministic = ""

    if not deterministic:
        sst_val = extract_sst_celsius(sst_summary)
        chl_val = extract_chlorophyll(chl_summary)
        risk = bloom_risk_label(chl_summary, chl_val)
        direction = _as_dict(sst_forecast).get("direction", "approximately stable")
        sst_part = f"{sst_val}°C" if sst_val is not None else "unavailable"
        chl_part = f"{chl_val} mg/m³" if chl_val is not None else "unavailable"
        deterministic = (
            f"Regional SST is {sst_part} with chlorophyll-a at {chl_part}. "
            f"Bloom screening is {risk}. SST outlook is {direction}."
        )

    advisory = llm_text or deterministic
    return {
        "advisory": advisory,
        "deterministic_advisory": deterministic,
        "llm_output": llm_text,
    }
