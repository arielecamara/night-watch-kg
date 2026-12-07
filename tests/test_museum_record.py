"""Painting node pointer to the Rijksmuseum Linked Art record, and the local snapshot sidecar."""
from night_watch_kg import museum_record
from night_watch_kg.load import PAINTING


def test_painting_dict_has_museum_pointer_properties():
    assert PAINTING["museum_uri"] == museum_record.MUSEUM_URI
    assert PAINTING["museum_record_format"] == museum_record.MUSEUM_RECORD_FORMAT
    assert PAINTING["museum_record_licence"] == museum_record.MUSEUM_RECORD_LICENCE
    assert PAINTING["museum_record_retrieved"] == museum_record.MUSEUM_RECORD_RETRIEVED
    # Catalogue facts are not copied onto the node.
    for key in ("maker", "materials", "medium", "artist", "width_cm", "height_cm"):
        assert key not in PAINTING


def test_snapshot_sidecar_when_present():
    if not museum_record.SNAPSHOT_PATH.is_file() or not museum_record.SIDECAR_PATH.is_file():
        return
    checks = museum_record.check_snapshot()
    assert all(checks.values()), checks
    side = museum_record.read_sidecar()
    assert set(side) >= {"url", "retrieved", "sha256"}
