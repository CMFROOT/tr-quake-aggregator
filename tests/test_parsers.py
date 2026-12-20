"""Unit tests for AFAD, Kandilli (KOERI), and EMSC parsers."""

import unittest
from datetime import datetime, timezone

from tr_quake_aggregator.sources import (
    parse_afad_payload,
    parse_emsc_payload,
    parse_koeri_text,
)


class TestParsers(unittest.TestCase):
    def test_parse_afad_payload_filters_and_normalizes(self) -> None:
        payload = [
            {
                "eventID": "738081",
                "location": "Doğanşehir (Malatya)",
                "latitude": "38.1745",
                "longitude": "37.8372",
                "depth": "7.59",
                "type": "ML",
                "magnitude": "4.2",
                "date": "2026-12-20T13:06:47",
            },
            {
                # Outside Turkey bounding box
                "eventID": "999999",
                "location": "Pacific Ocean",
                "latitude": "10.0",
                "longitude": "-120.0",
                "depth": "10.0",
                "type": "Mw",
                "magnitude": "6.1",
                "date": "2026-12-20T13:00:00",
            },
            {
                # Below min_magnitude
                "eventID": "738082",
                "location": "Muradiye (Van)",
                "latitude": "38.98",
                "longitude": "43.76",
                "depth": "5.0",
                "type": "ML",
                "magnitude": "1.2",
                "date": "2026-12-20T13:10:00",
            },
        ]

        reports = parse_afad_payload(payload, min_magnitude=2.0)
        self.assertEqual(len(reports), 1)
        rep = reports[0]
        self.assertEqual(rep.agency, "AFAD")
        self.assertEqual(rep.agency_event_id, "738081")
        self.assertAlmostEqual(rep.magnitude, 4.2)
        self.assertEqual(rep.origin_time, datetime(2026, 12, 20, 13, 6, 47, tzinfo=timezone.utc))
        self.assertEqual(rep.region, "Doğanşehir (Malatya)")

    def test_parse_koeri_text_converts_istanbul_time_to_utc(self) -> None:
        raw = """
---------- --------  --------  -------   ----------    ------------    --------------                                  --------------
2026.12.20 16:06:46  38.1813   37.8218        1.9      -.-  4.3  4.2   POLAT-DOGANSEHIR (MALATYA)                      İlksel
2026.12.20 16:10:00  38.1617   37.8370       10.8      -.-  2.0  -.-   POLAT-DOGANSEHIR (MALATYA)                      REVIZE01 (2026.12.20 16:15:00)
"""
        reports = parse_koeri_text(raw, min_magnitude=1.5)
        self.assertEqual(len(reports), 2)

        first = reports[0]
        self.assertEqual(first.agency, "Kandilli")
        # 16:06:46 UTC+3 == 13:06:46 UTC
        self.assertEqual(first.origin_time, datetime(2026, 12, 20, 13, 6, 46, tzinfo=timezone.utc))
        # Prefers Mw (4.2) when available
        self.assertEqual(first.magnitude_type, "Mw")
        self.assertAlmostEqual(first.magnitude, 4.2)
        self.assertEqual(first.region, "POLAT-DOGANSEHIR (MALATYA)")

        second = reports[1]
        self.assertEqual(second.magnitude_type, "ML")
        self.assertAlmostEqual(second.magnitude, 2.0)
        self.assertEqual(second.region, "POLAT-DOGANSEHIR (MALATYA)")

    def test_parse_emsc_payload(self) -> None:
        payload = {
            "type": "FeatureCollection",
            "features": [
                {
                    "id": "20261220_0000123",
                    "properties": {
                        "time": "2026-12-20T13:06:47.5Z",
                        "lat": 38.15,
                        "lon": 37.84,
                        "depth": 4.0,
                        "mag": 4.2,
                        "magtype": "ml",
                        "flynn_region": "EASTERN TURKEY",
                    },
                }
            ],
        }
        reports = parse_emsc_payload(payload, min_magnitude=2.0)
        self.assertEqual(len(reports), 1)
        rep = reports[0]
        self.assertEqual(rep.agency, "EMSC")
        self.assertEqual(rep.magnitude_type, "ML")
        self.assertAlmostEqual(rep.latitude, 38.15)
        self.assertEqual(rep.region, "EASTERN TURKEY")


if __name__ == "__main__":
    unittest.main()
