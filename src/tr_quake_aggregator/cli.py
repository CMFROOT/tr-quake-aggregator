"""Command-line interface for tr-quake-aggregator."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta, timezone

from .deduplicator import DeduplicationConfig, deduplicate_reports
from .models import MergedEarthquake, to_geojson_feature_collection
from .sources import fetch_all

ISTANBUL_TZ = timezone(timedelta(hours=3))


def format_table(events: list[MergedEarthquake]) -> str:
    if not events:
        return "No earthquakes matched the filter criteria."
    header = (
        f"{'TIME (UTC+3)':<19}  {'MAG':<7}  {'DEPTH':<7}  "
        f"{'AGENCIES':<20}  {'REGION'}"
    )
    sep = "-" * 88
    lines = [header, sep]
    for ev in events:
        ts = ev.origin_time.astimezone(ISTANBUL_TZ).strftime("%Y-%m-%d %H:%M:%S")
        mag = f"{ev.magnitude_type}{ev.magnitude:.1f}"
        depth = f"{ev.depth_km:.1f}km"
        agencies = ",".join(ev.agencies)
        lines.append(f"{ts:<19}  {mag:<7}  {depth:<7}  {agencies:<20}  {ev.region}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr-quake",
        description="Aggregate and deduplicate live Turkish earthquake feeds (AFAD, Kandilli, EMSC).",
    )
    parser.add_argument(
        "--hours",
        type=float,
        default=24.0,
        help="Lookback window in hours (default: 24)",
    )
    parser.add_argument(
        "--min-mag",
        type=float,
        default=2.0,
        help="Minimum earthquake magnitude (default: 2.0)",
    )
    parser.add_argument(
        "--sources",
        default="afad,koeri,emsc",
        help="Comma-separated agency list: afad,koeri,emsc (default: all)",
    )
    parser.add_argument(
        "--format",
        choices=("table", "json", "geojson"),
        default="table",
        help="Output format (default: table)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=30,
        help="Maximum number of events to output (default: 30, 0 for unlimited)",
    )
    parser.add_argument(
        "--max-dist-km",
        type=float,
        default=45.0,
        help="Max epicenter distance in km to merge reports (default: 45)",
    )
    parser.add_argument(
        "--max-time-s",
        type=float,
        default=25.0,
        help="Max origin time difference in seconds to merge reports (default: 25)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=12.0,
        help="HTTP timeout per agency in seconds (default: 12)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    sources = tuple(s.strip().lower() for s in args.sources.split(",") if s.strip())

    reports, errors = fetch_all(
        hours=args.hours,
        min_magnitude=args.min_mag,
        sources=sources,
        timeout=args.timeout,
    )
    for src, err in errors.items():
        print(f"[warn] {src} feed failed: {err}", file=sys.stderr)

    cfg = DeduplicationConfig(
        max_time_diff_s=args.max_time_s,
        max_distance_km=args.max_dist_km,
    )
    merged = deduplicate_reports(reports, config=cfg)
    if args.limit > 0:
        merged = merged[: args.limit]

    if args.format == "table":
        print(format_table(merged))
    elif args.format == "json":
        print(
            json.dumps(
                [ev.to_dict() for ev in merged], ensure_ascii=False, indent=2
            )
        )
    elif args.format == "geojson":
        print(
            json.dumps(
                to_geojson_feature_collection(merged),
                ensure_ascii=False,
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
