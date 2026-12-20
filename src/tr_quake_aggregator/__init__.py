"""Zero-dependency multi-agency earthquake aggregator for Turkey."""

from .deduplicator import DeduplicationConfig, deduplicate_reports
from .geo import TURKEY_BBOX, BoundingBox, haversine_km
from .models import AgencyReport, MergedEarthquake, to_geojson_feature_collection
from .sources import (
    fetch_afad,
    fetch_all,
    fetch_emsc,
    fetch_koeri,
    parse_afad_payload,
    parse_emsc_payload,
    parse_koeri_text,
)

__all__ = [
    "AgencyReport",
    "BoundingBox",
    "DeduplicationConfig",
    "MergedEarthquake",
    "TURKEY_BBOX",
    "deduplicate_reports",
    "fetch_afad",
    "fetch_all",
    "fetch_emsc",
    "fetch_koeri",
    "haversine_km",
    "parse_afad_payload",
    "parse_emsc_payload",
    "parse_koeri_text",
    "to_geojson_feature_collection",
]

__version__ = "0.1.0"
