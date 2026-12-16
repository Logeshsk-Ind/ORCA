import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app


class ChatEndpointTests(unittest.TestCase):
    def test_chat_runs_specialists_and_returns_advisory_without_external_llm(self):
        with (
            patch(
                "backend.graph.get_sst_timeseries",
                return_value={
                    "status": "success",
                    "metrics": {
                        "average_sst_celsius": 29.1,
                        "temperature_anomaly_celsius": 1.2,
                    },
                },
            ),
            patch(
                "backend.graph.get_sst_trend_forecast",
                return_value={
                    "status": "success",
                    "direction": "approximately stable",
                    "observed": [{"date": "2026-10-24", "sst": 29.1}],
                    "forecast": [],
                },
            ),
            patch(
                "backend.graph.get_chlorophyll_bbox",
                return_value={
                    "status": "success",
                    "chlor_a_mg_m3": 1.3,
                    "bloom_risk": "Normal chlorophyll screening level",
                },
            ),
            patch(
                "llm_advisor.generate_llm_advisory",
                return_value={"status": "error"},
            ),
            patch(
                "bio_tools.generate_gemini_advisory",
                return_value={"status": "error"},
            ),
        ):
            response = TestClient(app).post(
                "/api/chat",
                json={
                    "query": "What are current marine conditions?",
                    "bbox": {
                        "lat_min": 10,
                        "lat_max": 20,
                        "lon_min": 72,
                        "lon_max": 82,
                    },
                },
            )

        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["sst_summary"]["mean"], 29.1)
        self.assertEqual(result["chl_summary"]["chlor_a_mg_m3"], 1.3)
        self.assertTrue(result["advisory"])
        self.assertEqual(len(result["agent_trace"]), 5)


if __name__ == "__main__":
    unittest.main()
