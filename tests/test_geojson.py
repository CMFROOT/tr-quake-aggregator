"""Unit tests for GeoJSON serialization and CLI table formatting."""

import unittest
from datetime import datetime, timezone

from tr_quake_aggregator.cli import format_table
from tr_quake_aggregator.deduplicator import deduplicate_reports
from tr_quake_aggregator.geo import haversine_km
from tr_quake_aggregator.models import AgencyReport, to_geojson_feature_collection


class TestGeoJsonAndCli(unittest.TestCase):
    def test_haversine_known_distance(self) -> None:
        # Ankara (39.9334, 32.8597) to Istanbul (41.0082, 28.9784) ~ 350 km
        dist = haversine_km(39.9334, 32.8597, 41.0082, 28.9784)
        self.assertGreater(dist, 340.0)
        self.assertLess(dist, 360.0)

    def test_geojson_and_table_output(self) -> None:
        report = AgencyReport(
            agency="AFAD",
            agency_event_id="738081",
            origin_time=datetime(2026, 12, 20, 13, 6, 47, tzinfo=timezone.utc),
            latitude=38.1745,
            longitude=37.8372,
            depth_km=7.59,
            magnitude=4.2,
            magnitude_type="ML",
            region="Doğanşehir (Malatya)",
        )
        events = deduplicate_reports([report])
        fc = to_geojson_feature_collection(events)

        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(fc["metadata"]["count"], 1)
        feat = fc["features"][0]
        self.assertEqual(feat["geometry"]["type"], "Point")
        # GeoJSON coordinates are [lon, lat, depth]
        self.assertAlmostEqual(feat["geometry"]["coordinates"][0], 37.8372, places=4)
        self.assertAlmostEqual(feat["geometry"]["coordinates"][1], 38.1745, places=4)
        self.assertAlmostEqual(feat["geometry"]["coordinates"][2], 7.59, places=2)

        table = format_table(events)
        self.assertIn("2026-12-20 16:06:47", table)
        self.assertIn("ML4.2", table)
        self.assertIn("Doğanşehir (Malatya)", table)


if __name__ == "__main__":
    unittest.main()
