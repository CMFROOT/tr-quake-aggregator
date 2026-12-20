# tr-quake-aggregator

[![CI](https://github.com/CMFROOT/tr-quake-aggregator/actions/workflows/ci.yml/badge.svg)](https://github.com/CMFROOT/tr-quake-aggregator/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)

Zero-dependency Python library and CLI that aggregates live earthquake feeds for Turkey from **AFAD**, **Kandilli Observatory (KOERI)**, and **EMSC**, merges duplicate multi-agency reports via spatiotemporal clustering, and exports unified **JSON** or **RFC 7946 GeoJSON**.

> **Türkçe Özet:** Türkiye için **AFAD**, **Kandilli (KOERI)** ve **EMSC** açık deprem verilerini eşzamanlı çeken, aynı depreme ait farklı kurum bildirimlerini zaman/mesafe/büyüklük eşleştirmesiyle tekilleştiren, dış bağımlılıksız Python kütüphanesi ve komut satırı aracı.

---

## Features

- **Zero third-party dependencies** — built purely on the Python 3.10+ standard library (`urllib`, `concurrent.futures`, `dataclasses`, `json`).
- **Concurrent multi-agency ingestion** — fetches AFAD (`apiv2`), Kandilli/KOERI (`lst0.asp`, `windows-1254` + UTC+3 → UTC normalization), and EMSC (`fdsnws/event/1/query`) in parallel with graceful per-source fallback.
- **Spatiotemporal deduplication** — links cross-agency reports of the same physical earthquake using Haversine great-circle distance, origin-time delta, and magnitude tolerance while preventing chain-merging of back-to-back aftershocks.
- **Consensus metadata** — tracks `agencies`, `primary_agency`, `magnitude_spread`, and `location_spread_km` for every unified event.
- **Deterministic IDs & GeoJSON** — generates stable event IDs (`trq:<hash>`) and standard `FeatureCollection` output ready for MapLibre, Leaflet, QGIS, or PostGIS.

---

## Installation

```bash
pip install git+https://github.com/CMFROOT/tr-quake-aggregator.git
```

Or for local development:

```bash
git clone https://github.com/CMFROOT/tr-quake-aggregator.git
cd tr-quake-aggregator
pip install -e .
```

---

## CLI Usage

```bash
# Latest M2.5+ earthquakes in the last 24 hours (table view)
tr-quake --hours 24 --min-mag 2.5

# Export RFC 7946 GeoJSON for map layers
tr-quake --hours 12 --min-mag 2.0 --format geojson > turkey_quakes.geojson

# Query specific agencies with custom merge thresholds
tr-quake --sources afad,koeri --max-dist-km 35 --max-time-s 20 --format json
```

Example table output:

```text
TIME (UTC+3)         MAG      DEPTH    AGENCIES              REGION
----------------------------------------------------------------------------------------
2026-12-20 16:06:47  ML4.2    7.6km    AFAD,Kandilli,EMSC    Doğanşehir (Malatya)
```

---

## Python API

```python
from tr_quake_aggregator import (
    DeduplicationConfig,
    deduplicate_reports,
    fetch_all,
    to_geojson_feature_collection,
)

reports, errors = fetch_all(hours=12, min_magnitude=2.0)
events = deduplicate_reports(
    reports,
    config=DeduplicationConfig(max_time_diff_s=25.0, max_distance_km=45.0),
)

for ev in events[:5]:
    print(
        ev.event_id,
        ev.origin_time.isoformat(),
        f"{ev.magnitude_type}{ev.magnitude:.1f}",
        ev.agencies,
        ev.region,
    )

geojson = to_geojson_feature_collection(events)
```

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Data Attribution

All earthquake observations belong to their respective public seismic networks:
- **AFAD** — Afet ve Acil Durum Yönetimi Başkanlığı (`deprem.afad.gov.tr`)
- **KOERI** — Boğaziçi Üniversitesi Kandilli Rasathanesi ve Deprem Araştırma Enstitüsü (`koeri.boun.edu.tr`)
- **EMSC** — European-Mediterranean Seismological Centre (`seismicportal.eu`)

## License

MIT — see [LICENSE](LICENSE).
