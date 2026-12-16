import os
import logging

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


def generate_llm_advisory(
    user_query: str,
    sst_summary: dict,
    sst_forecast: dict,
    chl_summary: dict,
) -> dict:
    """
    Generate a conversational marine advisory from specialist evidence.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return {
            "status": "error",
            "output": "GEMINI_API_KEY is not set",
        }

    prompt = f"""
You are ORCA, an elite conversational Marine & Coastal AI Advisor.
The user is asking you this specific question: "{user_query}"

Here is the satellite telemetry retrieved for their selected bounding box:
- SST Summary: {sst_summary}
- SST Forecast: {sst_forecast}
- Chlorophyll-a & Bloom Risk: {chl_summary}

Your directives:
1. Answer their specific question directly, conversationally, and like an oceanographer.
2. If they ask about fishing viability, evaluate chlorophyll-a (about 1.0 to 3.0 mg/m³ can indicate productive waters; over 5.0 is a high screening level, not a confirmed bloom).
3. If they ask about safety, evaluate temperature extremes and bloom screening labels.
4. Keep the answer professional and concise (3-4 sentences), grounded strictly in the provided telemetry.
5. Do not invent missing measurements.
"""

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        output_text = (getattr(response, "text", None) or "").strip()
        if not output_text:
            return {
                "status": "error",
                "output": "Gemini returned an empty response",
            }
        return {
            "status": "success",
            "output": output_text,
        }
    except Exception as exc:
        logger.warning(
            "Current Gemini client failed; trying the legacy client (%s).",
            type(exc).__name__,
        )

    try:
        import google.generativeai as genai_legacy

        genai_legacy.configure(api_key=api_key)
        model = genai_legacy.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(prompt)
        output_text = (getattr(response, "text", None) or "").strip()
        if not output_text:
            return {
                "status": "error",
                "output": "Gemini returned an empty response",
            }
        return {
            "status": "success",
            "output": output_text,
        }
    except Exception as exc:
        logger.warning(
            "Gemini advisory generation failed (%s).",
            type(exc).__name__,
        )
        return {
            "status": "error",
            "output": "LLM advisory generation failed; deterministic advisory will be used.",
        }
