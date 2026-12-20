"""Spatiotemporal multi-agency earthquake deduplication and consensus."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone

from .geo import haversine_km
from .models import AgencyReport, MergedEarthquake

DEFAULT_AGENCY_PRIORITY: dict[str, int] = {
    "AFAD": 3,
    "Kandilli": 2,
    "EMSC": 1,
}


@dataclass(frozen=True)
class DeduplicationConfig:
    """Matching thresholds for linking reports of the same physical earthquake."""

    max_time_diff_s: float = 25.0
    max_distance_km: float = 45.0
    max_magnitude_diff: float = 1.2
    allow_same_agency_merge: bool = False


def _matches_cluster(
    report: AgencyReport,
    cluster: list[AgencyReport],
    config: DeduplicationConfig,
) -> bool:
    if not config.allow_same_agency_merge:
        if any(existing.agency == report.agency for existing in cluster):
            return False

    # Compare against every member in the cluster to prevent chain-merging
    # distinct back-to-back aftershocks.
    for existing in cluster:
        dt = abs(report.origin_timestamp - existing.origin_timestamp)
        if dt > config.max_time_diff_s:
            return False
        dmag = abs(report.magnitude - existing.magnitude)
        if dmag > config.max_magnitude_diff:
            return False
        dist = haversine_km(
            report.latitude,
            report.longitude,
            existing.latitude,
            existing.longitude,
        )
        if dist > config.max_distance_km:
            return False
    return True


def _stable_event_id(origin_time: datetime, latitude: float, longitude: float) -> str:
    # Quantize to 10-second and 0.1-degree buckets for deterministic cross-run IDs
    bucket_t = int(origin_time.timestamp() // 10)
    bucket_lat = round(latitude, 1)
    bucket_lon = round(longitude, 1)
    digest = hashlib.sha256(
        f"{bucket_t}:{bucket_lat:.1f}:{bucket_lon:.1f}".encode("ascii")
    ).hexdigest()[:12]
    return f"trq:{digest}"


def _build_merged(
    cluster: list[AgencyReport],
    priority: dict[str, int],
) -> MergedEarthquake:
    ordered = sorted(
        cluster,
        key=lambda r: (priority.get(r.agency, 0), r.origin_timestamp),
        reverse=True,
    )
    primary = ordered[0]

    mags = [r.magnitude for r in ordered]
    mag_spread = max(mags) - min(mags) if len(mags) > 1 else 0.0

    max_dist = 0.0
    for i, a in enumerate(ordered):
        for b in ordered[i + 1 :]:
            d = haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
            if d > max_dist:
                max_dist = d

    agencies = tuple(dict.fromkeys(r.agency for r in ordered))
    return MergedEarthquake(
        event_id=_stable_event_id(
            primary.origin_time, primary.latitude, primary.longitude
        ),
        primary_agency=primary.agency,
        agencies=agencies,
        origin_time=primary.origin_time.astimezone(timezone.utc),
        latitude=primary.latitude,
        longitude=primary.longitude,
        depth_km=primary.depth_km,
        magnitude=primary.magnitude,
        magnitude_type=primary.magnitude_type,
        region=primary.region,
        magnitude_spread=mag_spread,
        location_spread_km=max_dist,
        reports=tuple(ordered),
    )


def deduplicate_reports(
    reports: list[AgencyReport],
    *,
    config: DeduplicationConfig | None = None,
    agency_priority: dict[str, int] | None = None,
) -> list[MergedEarthquake]:
    """Group multi-agency reports of the same earthquake and sort newest-first."""
    cfg = config or DeduplicationConfig()
    prio = agency_priority or DEFAULT_AGENCY_PRIORITY

    # Process highest-priority agencies first, then newest first
    sorted_reports = sorted(
        reports,
        key=lambda r: (prio.get(r.agency, 0), r.origin_timestamp),
        reverse=True,
    )

    clusters: list[list[AgencyReport]] = []
    for report in sorted_reports:
        best_cluster: list[AgencyReport] | None = None
        best_score = float("inf")
        for cluster in clusters:
            if not _matches_cluster(report, cluster, cfg):
                continue
            lead = cluster[0]
            dt = abs(report.origin_timestamp - lead.origin_timestamp)
            dist = haversine_km(
                report.latitude, report.longitude, lead.latitude, lead.longitude
            )
            score = dt + (dist / 2.0)
            if score < best_score:
                best_score = score
                best_cluster = cluster

        if best_cluster is not None:
            best_cluster.append(report)
        else:
            clusters.append([report])

    merged = [_build_merged(c, prio) for c in clusters]
    merged.sort(key=lambda ev: ev.origin_time, reverse=True)
    return merged
