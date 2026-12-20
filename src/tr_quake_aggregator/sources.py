"""Public seismic feed fetchers and parsers (AFAD, Kandilli/KOERI, EMSC)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any

from .geo import TURKEY_BBOX, BoundingBox
from .models import AgencyReport

USER_AGENT = "tr-quake-aggregator/0.1.0 (+https://github.com/CMFROOT/tr-quake-aggregator)"

AFAD_FILTER_URL = "https://deprem.afad.gov.tr/apiv2/event/filter"
KOERI_RECENT_URL = "http://www.koeri.boun.edu.tr/scripts/lst0.asp"
EMSC_QUERY_URL = "https://www.seismicportal.eu/fdsnws/event/1/query"

ISTANBUL_TZ = timezone(timedelta(hours=3))

# Matches fixed-width KOERI rows:
# 2026.12.20 16:06:46  38.1813   37.8218        1.9      -.-  4.3  4.2   POLAT-DOGANSEHIR (MALATYA)   İlksel
_KOERI_LINE_RE = re.compile(
    r"^(?P<date>\d{4}\.\d{2}\.\d{2})\s+"
    r"(?P<time>\d{2}:\d{2}:\d{2})\s+"
    r"(?P<lat>-?\d+\.\d+)\s+"
    r"(?P<lon>-?\d+\.\d+)\s+"
    r"(?P<depth>\d+(?:\.\d+)?)\s+"
    r"(?P<md>-?\d+(?:\.\d+)?|-\.-)\s+"
    r"(?P<ml>-?\d+(?:\.\d+)?|-\.-)\s+"
    r"(?P<mw>-?\d+(?:\.\d+)?|-\.-)\s+"
    r"(?P<rest>.+?)\s*$"
)


def _http_get(url: str, timeout: float = 12.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, text/html;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _parse_iso_utc(raw: str) -> datetime:
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    # Python 3.10's datetime.fromisoformat requires 3 or 6 fractional digits.
    cleaned = re.sub(
        r"\.(\d+)(?=[+-]\d{2}:\d{2}|$)",
        lambda m: "." + (m.group(1) + "000000")[:6],
        cleaned,
    )
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _float_or_none(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s == "-.-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_afad_payload(
    payload: Any,
    *,
    bbox: BoundingBox = TURKEY_BBOX,
    min_magnitude: float = 0.0,
) -> list[AgencyReport]:
    """Parse AFAD apiv2 JSON list into normalized AgencyReport entries."""
    if not isinstance(payload, list):
        return []
    reports: list[AgencyReport] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        try:
            lat = float(item["latitude"])
            lon = float(item["longitude"])
            mag = float(item["magnitude"])
            depth = float(item.get("depth") or 0.0)
            raw_date = str(item.get("date") or item.get("eventDate") or "")
            if not raw_date:
                continue
            origin_time = _parse_iso_utc(raw_date)
        except (KeyError, TypeError, ValueError):
            continue

        if mag < min_magnitude or not bbox.contains(lat, lon):
            continue

        event_id = str(item.get("eventID") or item.get("id") or f"afad-{int(origin_time.timestamp())}")
        mag_type = str(item.get("type") or item.get("magnitudeType") or "ML").upper()
        region = str(item.get("location") or "").strip() or "Turkey"
        reports.append(
            AgencyReport(
                agency="AFAD",
                agency_event_id=event_id,
                origin_time=origin_time,
                latitude=lat,
                longitude=lon,
                depth_km=depth,
                magnitude=mag,
                magnitude_type=mag_type,
                region=region,
            )
        )
    return reports


def parse_koeri_text(
    raw_text: str,
    *,
    since: datetime | None = None,
    bbox: BoundingBox = TURKEY_BBOX,
    min_magnitude: float = 0.0,
) -> list[AgencyReport]:
    """Parse Kandilli Observatory (KOERI) fixed-width lst0.asp listing."""
    reports: list[AgencyReport] = []
    for line in raw_text.splitlines():
        m = _KOERI_LINE_RE.match(line.strip())
        if not m:
            continue
        try:
            local_dt = datetime.strptime(
                f"{m.group('date')} {m.group('time')}", "%Y.%m.%d %H:%M:%S"
            ).replace(tzinfo=ISTANBUL_TZ)
            origin_time = local_dt.astimezone(timezone.utc)
            lat = float(m.group("lat"))
            lon = float(m.group("lon"))
            depth = float(m.group("depth"))
        except ValueError:
            continue

        mw = _float_or_none(m.group("mw"))
        ml = _float_or_none(m.group("ml"))
        md = _float_or_none(m.group("md"))

        if mw is not None and mw > 0:
            mag, mag_type = mw, "Mw"
        elif ml is not None and ml > 0:
            mag, mag_type = ml, "ML"
        elif md is not None and md > 0:
            mag, mag_type = md, "Md"
        else:
            continue

        if since is not None and origin_time < since:
            continue
        if mag < min_magnitude or not bbox.contains(lat, lon):
            continue

        # Strip trailing KOERI status token (e.g. "İlksel" or "REVIZE01 (...)")
        rest = re.sub(
            r"\s+(?:[İI]lksel|REVIZE\d+.*)$",
            "",
            m.group("rest"),
            flags=re.IGNORECASE,
        ).strip()
        region = re.sub(r"\s{2,}", " ", rest) or "Turkey"
        event_id = f"koeri-{int(origin_time.timestamp())}-{lat:.3f}-{lon:.3f}"

        reports.append(
            AgencyReport(
                agency="Kandilli",
                agency_event_id=event_id,
                origin_time=origin_time,
                latitude=lat,
                longitude=lon,
                depth_km=depth,
                magnitude=mag,
                magnitude_type=mag_type,
                region=region,
            )
        )
    return reports


def parse_emsc_payload(
    payload: Any,
    *,
    bbox: BoundingBox = TURKEY_BBOX,
    min_magnitude: float = 0.0,
) -> list[AgencyReport]:
    """Parse EMSC SeismicPortal FDSN GeoJSON payload."""
    if not isinstance(payload, dict):
        return []
    features = payload.get("features")
    if not isinstance(features, list):
        return []

    reports: list[AgencyReport] = []
    for feat in features:
        if not isinstance(feat, dict):
            continue
        props = feat.get("properties") or {}
        try:
            lat = float(props["lat"])
            lon = float(props["lon"])
            mag = float(props["mag"])
            depth = abs(float(props.get("depth") or 0.0))
            origin_time = _parse_iso_utc(str(props["time"]))
        except (KeyError, TypeError, ValueError):
            continue

        if mag < min_magnitude or not bbox.contains(lat, lon):
            continue

        event_id = str(feat.get("id") or props.get("unid") or f"emsc-{int(origin_time.timestamp())}")
        mag_type = str(props.get("magtype") or "M").upper()
        region = str(props.get("flynn_region") or "").strip() or "Turkey"
        reports.append(
            AgencyReport(
                agency="EMSC",
                agency_event_id=event_id,
                origin_time=origin_time,
                latitude=lat,
                longitude=lon,
                depth_km=depth,
                magnitude=mag,
                magnitude_type=mag_type,
                region=region,
            )
        )
    return reports


def fetch_afad(
    *,
    hours: float = 24.0,
    min_magnitude: float = 0.0,
    bbox: BoundingBox = TURKEY_BBOX,
    timeout: float = 12.0,
) -> list[AgencyReport]:
    """Fetch recent earthquakes from AFAD public API."""
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=hours)
    qs = urllib.parse.urlencode(
        {
            "start": start.strftime("%Y-%m-%d %H:%M:%S"),
            "end": now.strftime("%Y-%m-%d %H:%M:%S"),
            "minlat": bbox.min_lat,
            "maxlat": bbox.max_lat,
            "minlon": bbox.min_lon,
            "maxlon": bbox.max_lon,
            "minmag": min_magnitude,
            "orderby": "timedesc",
        }
    )
    raw = _http_get(f"{AFAD_FILTER_URL}?{qs}", timeout=timeout)
    payload = json.loads(raw.decode("utf-8", errors="replace"))
    return parse_afad_payload(payload, bbox=bbox, min_magnitude=min_magnitude)


def fetch_koeri(
    *,
    hours: float = 24.0,
    min_magnitude: float = 0.0,
    bbox: BoundingBox = TURKEY_BBOX,
    timeout: float = 12.0,
) -> list[AgencyReport]:
    """Fetch recent earthquakes from Kandilli Observatory (KOERI)."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    raw = _http_get(KOERI_RECENT_URL, timeout=timeout)
    text = raw.decode("windows-1254", errors="replace")
    return parse_koeri_text(
        text, since=since, bbox=bbox, min_magnitude=min_magnitude
    )


def fetch_emsc(
    *,
    hours: float = 24.0,
    min_magnitude: float = 0.0,
    bbox: BoundingBox = TURKEY_BBOX,
    timeout: float = 12.0,
) -> list[AgencyReport]:
    """Fetch recent earthquakes from EMSC FDSN web service."""
    start = datetime.now(timezone.utc) - timedelta(hours=hours)
    qs = urllib.parse.urlencode(
        {
            "format": "json",
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "minlat": bbox.min_lat,
            "maxlat": bbox.max_lat,
            "minlon": bbox.min_lon,
            "maxlon": bbox.max_lon,
            "minmag": min_magnitude,
            "limit": 500,
        }
    )
    raw = _http_get(f"{EMSC_QUERY_URL}?{qs}", timeout=timeout)
    if not raw.strip():
        return []
    payload = json.loads(raw.decode("utf-8", errors="replace"))
    return parse_emsc_payload(payload, bbox=bbox, min_magnitude=min_magnitude)


def fetch_all(
    *,
    hours: float = 24.0,
    min_magnitude: float = 0.0,
    bbox: BoundingBox = TURKEY_BBOX,
    sources: tuple[str, ...] = ("afad", "koeri", "emsc"),
    timeout: float = 12.0,
) -> tuple[list[AgencyReport], dict[str, str]]:
    """Fetch requested agencies concurrently; returns (reports, errors_by_source)."""
    dispatch = {
        "afad": fetch_afad,
        "koeri": fetch_koeri,
        "emsc": fetch_emsc,
    }
    selected = [s.lower() for s in sources if s.lower() in dispatch]
    reports: list[AgencyReport] = []
    errors: dict[str, str] = {}

    with ThreadPoolExecutor(max_workers=max(1, len(selected))) as pool:
        future_map = {
            pool.submit(
                dispatch[name],
                hours=hours,
                min_magnitude=min_magnitude,
                bbox=bbox,
                timeout=timeout,
            ): name
            for name in selected
        }
        for fut in as_completed(future_map):
            name = future_map[fut]
            try:
                reports.extend(fut.result())
            except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
                errors[name] = str(exc)

    return reports, errors
