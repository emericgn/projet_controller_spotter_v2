from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_station_events as bse

STATIONS_CSV = REPO_ROOT / "data" / "zurich_stations.csv"


def _run_build(tmp_path: Path, messages: list[dict[str, str]]) -> list[dict[str, str]]:
    input_jsonl = tmp_path / "messages.jsonl"
    output_csv = tmp_path / "station_events.csv"
    input_jsonl.write_text(
        "\n".join(json.dumps(msg, ensure_ascii=False) for msg in messages) + "\n",
        encoding="utf-8",
    )
    bse.build_station_events(
        input_jsonl=input_jsonl,
        stations_csv=STATIONS_CSV,
        output_csv=output_csv,
        unmatched_output_csv=None,
        fuzzy_score_cutoff=90,
    )
    with output_csv.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize(
    ("text", "expected_station", "expected_status", "expected_method"),
    [
        ("Tram 11 richtung Bellevue", "Zürich, Bellevue", "matched", "alias"),
        ("Im Tram richtung Stadelhofen", "Zürich Stadelhofen", "matched", "alias"),
        ("Bei der Station richtung Zürich HB", "Zürich HB", "matched", "exact"),
        ("Am Bahnhof richtung Central", "Zürich, Central", "matched", "alias"),
        ("Tram richtung nirgendwo", "unmatched", "unmatched", "none"),
    ],
)
def test_direction_prefix_does_not_match_generic_keywords(
    tmp_path: Path,
    text: str,
    expected_station: str,
    expected_status: str,
    expected_method: str,
) -> None:
    rows = _run_build(
        tmp_path,
        [{"sent_at": "2026-03-08T10:00:00Z", "text": text}],
    )
    assert len(rows) == 1
    row = rows[0]
    assert row["station"] == expected_station
    assert row["match_status"] == expected_status
    assert row["match_method"] == expected_method


@pytest.mark.parametrize(
    ("text", "expected_station"),
    [
        ("Enge richtung Bellevue", "Zürich Enge"),
        ("Kappeli richtung Altstetten", "Zürich, Kappeli"),
        ("Sihlpost richtung Oerlikon", "Zürich HB Sihlpost"),
    ],
)
def test_direction_prefix_token_fallback_preserves_station_tokens(
    tmp_path: Path,
    text: str,
    expected_station: str,
) -> None:
    rows = _run_build(
        tmp_path,
        [{"sent_at": "2026-03-08T10:00:00Z", "text": text}],
    )
    assert len(rows) == 1
    row = rows[0]
    assert row["station"] == expected_station
    assert row["match_status"] == "matched"
    assert row["match_method"] == "direction_token"


def test_non_transport_direction_messages_skip_prefix_heuristics(tmp_path: Path) -> None:
    rows = _run_build(
        tmp_path,
        [
            {
                "sent_at": "2026-03-08T10:00:00Z",
                "text": "Autokontrolle Fahrzeugkontrolle beim Dorf richtung Stadt",
            },
            {
                "sent_at": "2026-03-08T10:01:00Z",
                "text": "Velokontrolle Verkehrskontrolle Stauffacherr richtung nirgendwo",
            },
        ],
    )
    assert len(rows) == 2
    for row in rows:
        assert row["event_scope"] == "non_transport"
        assert row["match_status"] == "unmatched"
        assert row["match_method"] == "non_transport"
        assert row["station"] == "unmatched"
