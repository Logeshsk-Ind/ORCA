import logging
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests

from backend.services import windy_client
from backend.services.windy_client import (
    WindyAPIError,
    get_current_weather,
    get_forecast,
)


class WindyClientTests(unittest.TestCase):
    def setUp(self):
        self.key_patch = patch(
            "backend.services.windy_client.WINDY_API_KEY",
            "test-secret",
        )
        self.key_patch.start()
        self.addCleanup(self.key_patch.stop)

    @patch("backend.services.windy_client.requests.post")
    def test_forecast_normalizes_windy_response_and_request(self, post):
        timestamp = int(
            datetime(2026, 10, 24, 10, tzinfo=timezone.utc).timestamp() * 1000
        )
        response = Mock()
        response.json.return_value = {
            "ts": [timestamp, timestamp + 3 * 60 * 60 * 1000],
            "temp-surface": [29.5, 31.0],
            "rh-surface": [70, 65],
            "precip-surface": [0, 0.2],
            "wind_u-surface": [3, 0],
            "wind_v-surface": [4, 2],
            "gust-surface": [6, 5],
            "lclouds-surface": [20, 50],
            "mclouds-surface": [10, 30],
            "hclouds-surface": [0, 20],
        }
        post.return_value = response

        result = get_forecast(15.5, 73.8)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["source"], "Windy")
        self.assertEqual(result["current"]["temperature_c"], 29.5)
        self.assertEqual(result["current"]["wind_speed_kmh"], 18.0)
        self.assertEqual(result["current"]["wind_gusts_kmh"], 21.6)
        self.assertAlmostEqual(
            result["current"]["wind_direction_deg"],
            216.87,
            places=2,
        )
        self.assertEqual(result["daily"][0]["temperature_max_c"], 31.0)
        self.assertEqual(result["daily"][0]["condition"], "Rain")
        self.assertEqual(post.call_args.kwargs["timeout"], 10)
        self.assertEqual(post.call_args.kwargs["json"]["key"], "test-secret")
        self.assertIn("windGust", post.call_args.kwargs["json"]["parameters"])
        self.assertNotIn("gust", post.call_args.kwargs["json"]["parameters"])

    @patch("backend.services.windy_client.requests.post")
    def test_retries_three_times_and_does_not_log_secrets(self, post):
        post.side_effect = requests.Timeout("failed with test-secret")

        with self.assertLogs(windy_client.logger, logging.WARNING) as captured:
            with self.assertRaises(WindyAPIError):
                get_forecast(15.5, 73.8)

        self.assertEqual(post.call_count, 4)
        self.assertTrue(all(call.kwargs["timeout"] == 10 for call in post.call_args_list))
        self.assertNotIn("test-secret", "\n".join(captured.output))

    @patch("backend.services.windy_client.requests.post")
    def test_does_not_retry_non_retryable_client_errors(self, post):
        response = Mock()
        response.status_code = 400
        response.raise_for_status.side_effect = requests.HTTPError(
            response=response
        )
        post.return_value = response

        with self.assertRaisesRegex(WindyAPIError, "after 1 attempt"):
            get_forecast(15.5, 73.8)

        post.assert_called_once()

    @patch("backend.services.windy_client.get_forecast")
    def test_current_weather_returns_structured_current_conditions(self, forecast):
        forecast.return_value = {
            "status": "success",
            "source": "Windy",
            "timezone": "UTC",
            "current": {"temperature_c": 29.5},
            "daily": [{"date": "2026-10-24"}],
        }

        result = get_current_weather(15.5, 73.8)

        self.assertEqual(result["current"]["temperature_c"], 29.5)
        self.assertNotIn("daily", result)
        forecast.assert_called_once_with(15.5, 73.8)

    @patch("backend.services.windy_client.WINDY_API_KEY", None)
    @patch("backend.services.windy_client.requests.post")
    def test_missing_key_fails_without_request(self, post):
        with self.assertRaisesRegex(WindyAPIError, "not configured"):
            get_forecast(15.5, 73.8)
        post.assert_not_called()

    @patch("backend.services.windy_client.requests.post")
    def test_invalid_response_is_reported_without_retrying(self, post):
        response = Mock()
        response.json.return_value = {"unexpected": []}
        post.return_value = response

        with self.assertRaisesRegex(WindyAPIError, "timestamps"):
            get_forecast(15.5, 73.8)
        post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
