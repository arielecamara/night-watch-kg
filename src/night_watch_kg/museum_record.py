"""Pointer to the Rijksmuseum Linked Art record for SK-C-5.

The snapshot under data/raw/museum_record/ is git-ignored (covered by data/raw/).
Catalogue facts (maker, materials, official titles, physical dimensions) stay in
that record and are not copied onto the Painting node.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .config import DATA_RAW_DIR

MUSEUM_URI = "https://id.rijksmuseum.nl/200107928"
MUSEUM_RECORD_FORMAT = "Linked Art JSON-LD (CIDOC-CRM)"
MUSEUM_RECORD_LICENCE = "CC0 1.0"
# Date the local snapshot was retrieved (Europe/Amsterdam calendar date, ISO).
MUSEUM_RECORD_RETRIEVED = "2026-12-07"

SNAPSHOT_PATH = DATA_RAW_DIR / "museum_record" / "200107928.jsonld"
SIDECAR_PATH = DATA_RAW_DIR / "museum_record" / "200107928.sidecar.json"

PAINTING_MUSEUM_PROPERTIES = {
    "museum_uri": MUSEUM_URI,
    "museum_record_format": MUSEUM_RECORD_FORMAT,
    "museum_record_licence": MUSEUM_RECORD_LICENCE,
    "museum_record_retrieved": MUSEUM_RECORD_RETRIEVED,
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_sidecar(path: Path = SIDECAR_PATH) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    required = ("url", "retrieved", "sha256")
    missing = [k for k in required if k not in data]
    if missing:
        raise ValueError(f"sidecar missing keys: {missing}")
    return data


def check_snapshot(snapshot: Path = SNAPSHOT_PATH, sidecar: Path = SIDECAR_PATH) -> dict:
    """Return a dict of checks when both files are present."""
    side = read_sidecar(sidecar)
    digest = sha256_file(snapshot)
    return {
        "url": side["url"] == MUSEUM_URI,
        "retrieved": side["retrieved"] == MUSEUM_RECORD_RETRIEVED,
        "sha256_matches_file": side["sha256"] == digest,
        "jsonld_parses": json.loads(snapshot.read_text(encoding="utf-8")).get("id") == MUSEUM_URI,
    }
