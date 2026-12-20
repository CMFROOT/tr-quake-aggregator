"""Unit tests for spatiotemporal multi-agency deduplication."""

import unittest
from datetime import datetime, timezone

from tr_quake_aggregator.deduplicator import DeduplicationConfig, deduplicate_reports
from tr_quake_aggregator.models import AgencyReport


class TestDeduplicator(unittest.TestCase):
    def test_merges_three_agencies_for_same_event(self) -> None:
        reports = [
            AgencyReport(
                agency="EMSC",
                agency_event_id="e1",
                origin_time=datetime(2026, 12, 20, 13, 6, 47, 500000, tzinfo=timezone.utc),
                latitude=38.15,
                longitude=37.84,
                depth_km=4.0,
                magnitude=4.2,
                magnitude_type="ML",
                region="EASTERN TURKEY",
            ),
            AgencyReport(
                agency="Kandilli",
                agency_event_id="k1",
                origin_time=datetime(2026, 12, 20, 13, 6, 46, tzinfo=timezone.utc),
                latitude=38.1813,
                longitude=37.8218,
                depth_km=1.9,
                magnitude=4.3,
                magnitude_type="ML",
                region="POLAT-DOGANSEHIR (MALATYA)",
            ),
            AgencyReport(
                agency="AFAD",
                agency_event_id="a1",
                origin_time=datetime(2026, 12, 20, 13, 6, 47, tzinfo=timezone.utc),
                latitude=38.1745,
                longitude=37.8372,
                depth_km=7.59,
                magnitude=4.2,
                magnitude_type="ML",
                region="Doğanşehir (Malatya)",
            ),
        ]

        merged = deduplicate_reports(reports)
        self.assertEqual(len(merged), 1)
        ev = merged[0]
        self.assertTrue(ev.is_multi_agency)
        self.assertEqual(ev.primary_agency, "AFAD")
        self.assertEqual(ev.agencies, ("AFAD", "Kandilli", "EMSC"))
        self.assertAlmostEqual(ev.magnitude_spread, 0.1, places=2)
        self.assertLess(ev.location_spread_km, 5.0)
        self.assertTrue(ev.event_id.startswith("trq:"))

    def test_does_not_merge_distinct_aftershocks_from_same_agency(self) -> None:
        reports = [
            AgencyReport(
                agency="AFAD",
                agency_event_id="a1",
                origin_time=datetime(2026, 12, 20, 13, 6, 47, tzinfo=timezone.utc),
                latitude=38.17,
                longitude=37.83,
                depth_km=7.0,
                magnitude=4.2,
                magnitude_type="ML",
                region="Doğanşehir (Malatya)",
            ),
            AgencyReport(
                agency="AFAD",
                agency_event_id="a2",
                origin_time=datetime(2026, 12, 20, 13, 7, 2, tzinfo=timezone.utc),
                latitude=38.18,
                longitude=37.84,
                depth_km=7.5,
                magnitude=3.6,
                magnitude_type="ML",
                region="Doğanşehir (Malatya)",
            ),
        ]

        merged = deduplicate_reports(reports)
        self.assertEqual(len(merged), 2)
        # Newest first
        self.assertAlmostEqual(merged[0].magnitude, 3.6)
        self.assertAlmostEqual(merged[1].magnitude, 4.2)

    def test_does_not_merge_simultaneous_distant_events(self) -> None:
        reports = [
            AgencyReport(
                agency="AFAD",
                agency_event_id="van1",
                origin_time=datetime(2026, 12, 20, 13, 6, 47, tzinfo=timezone.utc),
                latitude=39.00,
                longitude=43.80,
                depth_km=6.0,
                magnitude=3.5,
                magnitude_type="ML",
                region="Muradiye (Van)",
            ),
            AgencyReport(
                agency="Kandilli",
                agency_event_id="izm1",
                origin_time=datetime(2026, 12, 20, 13, 6, 49, tzinfo=timezone.utc),
                latitude=38.42,
                longitude=27.14,
                depth_km=8.0,
                magnitude=3.4,
                magnitude_type="ML",
                region="Izmir",
            ),
        ]

        merged = deduplicate_reports(reports, config=DeduplicationConfig(max_distance_km=45.0))
        self.assertEqual(len(merged), 2)


if __name__ == "__main__":
    unittest.main()
