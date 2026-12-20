"""Data models and GeoJSON serialization for multi-agency seismic reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class AgencyReport:
    """A normalized earthquake observation from a single seismic agency."""

    agency: str
    agency_event_id: str
    origin_time: datetime
    latitude: float
    longitude: float
    depth_km: float
    magnitude: float
    magnitude_type: str
    region: str

    def __post_init__(self) -> None:
        if self.origin_time.tzinfo is None:
            raise ValueError("origin_time must be timezone-aware (UTC)")

    @property
    def origin_timestamp(self) -> float:
        return self.origin_time.timestamp()

    def to_dict(self) -> dict[str, Any]:
        return {
            "agency": self.agency,
            "agency_event_id": self.agency_event_id,
            "origin_time": self.origin_time.astimezone(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "latitude": round(self.latitude, 4),
            "longitude": round(self.longitude, 4),
            "depth_km": round(self.depth_km, 2),
            "magnitude": round(self.magnitude, 2),
            "magnitude_type": self.magnitude_type,
            "region": self.region,
        }


@dataclass(frozen=True)
class MergedEarthquake:
    """Unified earthquake event synthesized from one or more agency reports."""

    event_id: str
    primary_agency: str
    agencies: tuple[str, ...]
    origin_time: datetime
    latitude: float
    longitude: float
    depth_km: float
    magnitude: float
    magnitude_type: str
    region: str
    magnitude_spread: float
    location_spread_km: float
    reports: tuple[AgencyReport, ...] = field(default_factory=tuple)

    @property
    def is_multi_agency(self) -> bool:
        return len(self.agencies) >= 2

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "primary_agency": self.primary_agency,
            "agencies": list(self.agencies),
            "agency_count": len(self.agencies),
            "origin_time": self.origin_time.astimezone(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "latitude": round(self.latitude, 4),
            "longitude": round(self.longitude, 4),
            "depth_km": round(self.depth_km, 2),
            "magnitude": round(self.magnitude, 2),
            "magnitude_type": self.magnitude_type,
            "region": self.region,
            "magnitude_spread": round(self.magnitude_spread, 2),
            "location_spread_km": round(self.location_spread_km, 2),
            "reports": [r.to_dict() for r in self.reports],
        }

    def to_geojson_feature(self) -> dict[str, Any]:
        props = self.to_dict()
        props.pop("latitude", None)
        props.pop("longitude", None)
        return {
            "type": "Feature",
            "id": self.event_id,
            "geometry": {
                "type": "Point",
                "coordinates": [
                    round(self.longitude, 4),
                    round(self.latitude, 4),
                    round(self.depth_km, 2),
                ],
            },
            "properties": props,
        }


def to_geojson_feature_collection(
    events: list[MergedEarthquake],
) -> dict[str, Any]:
    """Serialize merged earthquakes to an RFC 7946 GeoJSON FeatureCollection."""
    return {
        "type": "FeatureCollection",
        "metadata": {
            "generated_at": datetime.now(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "count": len(events),
        },
        "features": [ev.to_geojson_feature() for ev in events],
    }
