import unittest

from backend.inference import (
    build_risk_summary,
    extract_chlorophyll,
    extract_sst_celsius,
    flatten_forecast,
    flatten_sst_summary,
)


class InferenceTests(unittest.TestCase):
    def test_extractors_ignore_non_finite_measurements(self):
        self.assertIsNone(extract_sst_celsius({"mean": float("nan")}))
        self.assertIsNone(extract_chlorophyll({"mean": float("inf")}))

    def test_flatten_sst_marks_missing_measurement_as_error(self):
        result = flatten_sst_summary({"status": "error", "message": "no data"})
        self.assertEqual(result["status"], "error")
        self.assertIsNone(result.get("mean"))

    def test_flatten_forecast_preserves_zero_change(self):
        result = flatten_forecast(
            {
                "status": "success",
                "change_over_outlook_celsius": 0,
                "outlook": {"change_over_outlook_celsius": 1.5},
            }
        )
        self.assertEqual(result["change_over_outlook_celsius"], 0)

    def test_flatten_forecast_normalizes_series(self):
        result = flatten_forecast(
            {
                "observed": [{"date": "2026-10-20", "sst": 28.12345}],
                "forecast": [{"date": "2026-10-21", "sst_celsius": 28.2}],
            }
        )
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["observed"][0]["sst"], 28.123)
        self.assertEqual(result["forecast"][0]["sst"], 28.2)

    def test_risk_summary_explains_partial_data(self):
        result = build_risk_summary(
            {"status": "success", "metrics": {"temperature_anomaly_celsius": 1.2}},
            {"status": "error", "bloom_risk": "INDETERMINATE"},
        )
        self.assertEqual(result["risk_level"], "HIGH")
        self.assertEqual(result["coverage"], "partial")
        self.assertIn("not a confirmed", result["indicators"]["marine_heat_stress"]["explanation"])

    def test_zero_measurements_are_not_treated_as_missing(self):
        from bio_tools import get_incois_advisory

        result = get_incois_advisory(
            sst_summary={"mean": 0},
            chlorophyll_summary={"chlor_a_mg_m3": 0},
        )

        self.assertIn("within a moderate range", result["advisory"])
        self.assertIn("does not indicate", result["advisory"])

    def test_risk_summary_does_not_call_missing_data_low_risk(self):
        result = build_risk_summary({"status": "error"}, {"status": "error"})
        self.assertEqual(result["risk_level"], "INSUFFICIENT DATA")
        self.assertEqual(result["coverage"], "none")


if __name__ == "__main__":
    unittest.main()
