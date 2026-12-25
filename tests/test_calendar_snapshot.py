import json
from datetime import datetime, timedelta

import pytest

from club_calendar.club import CLUBS
from club_calendar.models import TURKEY_TZ
from scripts.use_calendar_snapshot import RETRY, apply, checksum, feed_names, output_names

NOW = datetime(2026, 12, 26, 0, 20, tzinfo=TURKEY_TZ)


@pytest.fixture
def snapshot_and_docs(tmp_path):
    snapshot = tmp_path / "snapshot"
    docs = tmp_path / "docs"
    docs.mkdir()
    manifest = {"schema": 1, "generated_at": NOW.isoformat(), "clubs": {}}
    for club in CLUBS:
        source = snapshot / club
        source.mkdir(parents=True)
        previous = {name: checksum(b"previous") for name in feed_names(club)}
        output = {}
        for name in output_names(club):
            body = f"{club}/{name}".encode()
            (source / name).write_bytes(body)
            output[name] = checksum(body)
        manifest["clubs"][club] = {"previous": previous, "output": output}
    (snapshot / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name in feed_names("fenerbahce"):
        (docs / name).write_bytes(b"previous")
    return snapshot, docs


def test_applies_only_the_selected_club_and_can_be_applied_again(snapshot_and_docs):
    snapshot, docs = snapshot_and_docs
    assert apply(snapshot, docs, "fenerbahce", NOW, scheduled=True) == 0
    assert (docs / "index.html").read_bytes() == b"fenerbahce/index.html"
    assert {path.name for path in docs.iterdir()} == set(output_names("fenerbahce"))
    assert apply(snapshot, docs, "fenerbahce", NOW, scheduled=True) == 0


def test_waits_if_the_published_feed_is_newer_or_the_snapshot_is_stale(snapshot_and_docs):
    snapshot, docs = snapshot_and_docs
    assert apply(snapshot, docs, "fenerbahce", NOW + timedelta(hours=8), scheduled=True) == RETRY
    (docs / "fenerbahce-all.ics").write_bytes(b"updated after collection")
    assert apply(snapshot, docs, "fenerbahce", NOW, scheduled=True) == RETRY
    assert not (docs / "index.html").exists()


def test_a_damaged_output_never_partially_replaces_the_site(snapshot_and_docs):
    snapshot, docs = snapshot_and_docs
    (snapshot / "fenerbahce" / "last_check.txt").write_bytes(b"changed after collection")
    with pytest.raises(ValueError, match="özeti uyuşmuyor"):
        apply(snapshot, docs, "fenerbahce", NOW, scheduled=True)
    assert (docs / "fenerbahce-all.ics").read_bytes() == b"previous"
    assert not (docs / "index.html").exists()
