import unittest
from unittest.mock import Mock, patch

from backend.environment import search_locations


class EnvironmentTests(unittest.TestCase):
    @patch("backend.environment.requests.get")
    def test_search_locations_normalizes_open_meteo_results(self, get):
        response = Mock()
        response.json.return_value = {
            "results": [
                {
                    "name": "Goa",
                    "country": "India",
                    "latitude": 15.5,
                    "longitude": 73.8,
                    "timezone": "Asia/Kolkata",
                }
            ]
        }
        get.return_value = response

        results = search_locations("Goa")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Goa")
        self.assertEqual(results[0]["latitude"], 15.5)
        response.raise_for_status.assert_called_once()

if __name__ == "__main__":
    unittest.main()
