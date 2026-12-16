import unittest

from backend.validation import validate_bbox, validate_coordinates


class ValidateBboxTests(unittest.TestCase):
    def test_accepts_valid_bbox(self):
        validate_bbox(
            {
                "lat_min": 10,
                "lat_max": 20,
                "lon_min": 70,
                "lon_max": 80,
            }
        )

    def test_rejects_missing_coordinate(self):
        with self.assertRaisesRegex(ValueError, "Missing bbox fields"):
            validate_bbox({"lat_min": 10})

    def test_rejects_reversed_bounds(self):
        with self.assertRaisesRegex(ValueError, "lat_min must be smaller"):
            validate_bbox(
                {
                    "lat_min": 20,
                    "lat_max": 10,
                    "lon_min": 70,
                    "lon_max": 80,
                }
            )

    def test_rejects_out_of_range_coordinate(self):
        with self.assertRaisesRegex(ValueError, "lon_max must be between"):
            validate_bbox(
                {
                    "lat_min": 10,
                    "lat_max": 20,
                    "lon_min": 70,
                    "lon_max": 181,
                }
            )

    def test_rejects_non_finite_coordinate(self):
        with self.assertRaisesRegex(ValueError, "lat_min must be a finite"):
            validate_bbox(
                {
                    "lat_min": float("nan"),
                    "lat_max": 20,
                    "lon_min": 70,
                    "lon_max": 80,
                }
            )

    def test_coordinate_validation_accepts_world_bounds(self):
        validate_coordinates(90, 180)
        validate_coordinates(-90, -180)

    def test_coordinate_validation_rejects_non_finite_values(self):
        with self.assertRaisesRegex(ValueError, "latitude must be finite"):
            validate_coordinates(float("inf"), 0)


if __name__ == "__main__":
    unittest.main()
