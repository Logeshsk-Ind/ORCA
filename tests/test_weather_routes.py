import unittest
from unittest.mock import patch

from backend.main import current_weather, weather_forecast


class WeatherRouteTests(unittest.TestCase):
    @patch("backend.main.get_forecast")
    def test_forecast_route_uses_windy_client(self, get_forecast):
        get_forecast.return_value = {"status": "success", "source": "Windy"}

        result = weather_forecast(lat=15.5, lon=73.8)

        self.assertEqual(result["source"], "Windy")
        get_forecast.assert_called_once_with(15.5, 73.8)

    @patch("backend.main.get_current_weather")
    def test_current_route_uses_windy_client(self, get_current):
        get_current.return_value = {
            "status": "success",
            "source": "Windy",
            "current": {"temperature_c": 29.5},
        }

        result = current_weather(lat=15.5, lon=73.8)

        self.assertEqual(result["current"]["temperature_c"], 29.5)
        get_current.assert_called_once_with(15.5, 73.8)


if __name__ == "__main__":
    unittest.main()
