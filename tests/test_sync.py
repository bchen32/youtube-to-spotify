import json

import pytest

from yt2spotify import report
from yt2spotify.matching import REASON_UNAVAILABLE
from yt2spotify.models import Status, Video
from yt2spotify.storage import RunRecord, SearchCache
from yt2spotify.sync import STATUS_ADDED, STATUS_ALREADY, STATUS_WILL_ADD, sync, undo
from tests.fakes import FakeSpotify, track

URL = "https://www.youtube.com/playlist?list=TEST"

LUCKY = track("Daft Punk", "Get Lucky")
RHAPSODY = track("Queen", "Bohemian Rhapsody")
COVER = track("Cover Band", "Halo")

VIDEOS = [
    Video("v1", "Daft Punk - Get Lucky (Official Audio)", "DaftPunkVEVO"),
    Video("v2", "Bohemian Rhapsody", "Queen - Topic"),
    Video("v3", "Beyonce - Halo", "someone"),
    Video("v4", "[Deleted video]", None),
    Video("v5", "Daft Punk - Get Lucky [HD]", "fan upload"),  # same song again
]

CATALOG = {
    "Daft Punk Get Lucky": [LUCKY],
    "Queen Bohemian Rhapsody": [RHAPSODY],
    "Beyonce Halo": [COVER],
}


@pytest.fixture
def api():
    return FakeSpotify(dict(CATALOG))


def run(api, tmp_path, *, apply, liked=True, playlist_name=None):
    cache = SearchCache(tmp_path / "cache.json")
    return sync(VIDEOS, URL, api, cache, liked=liked, playlist_name=playlist_name,
                apply=apply, runs_dir=tmp_path / "runs")


def test_matching_results(api, tmp_path):
    results = run(api, tmp_path, apply=False).results
    assert [r.status for r in results] == [
        Status.MATCHED, Status.MATCHED, Status.REVIEW, Status.REVIEW, Status.MATCHED,
    ]
    assert results[2].track == COVER
    assert results[3].reason == REASON_UNAVAILABLE


def test_preview_changes_nothing(api, tmp_path):
    result = run(api, tmp_path, apply=False, playlist_name="Mix")
    assert api.liked == [] and api.playlists == {}
    assert result.record is None
    assert not (tmp_path / "runs").exists()
    liked, playlist = result.outcomes
    assert liked.to_add == (LUCKY.uri, RHAPSODY.uri)
    assert liked.status(LUCKY.uri) == STATUS_WILL_ADD
    assert playlist.to_add == (LUCKY.uri, RHAPSODY.uri)


def test_apply_adds_once_and_skips_what_is_already_there(api, tmp_path):
    api.liked = [RHAPSODY.uri]
    result = run(api, tmp_path, apply=True)
    assert api.liked == [RHAPSODY.uri, LUCKY.uri]
    outcome = result.outcomes[0]
    assert outcome.status(RHAPSODY.uri) == STATUS_ALREADY
    assert outcome.status(LUCKY.uri) == STATUS_ADDED
    assert json.loads(result.record.path.read_text())["liked"] == [LUCKY.uri]


def test_second_apply_adds_nothing_and_writes_no_record(api, tmp_path):
    run(api, tmp_path, apply=True, playlist_name="Mix")
    second = run(api, tmp_path, apply=True, playlist_name="Mix")
    assert all(o.to_add == () for o in second.outcomes)
    assert not second.record.path.exists()
    assert len(api.playlists) == 1
    assert api.playlists["pl1"]["uris"] == [LUCKY.uri, RHAPSODY.uri]


def test_search_cache_avoids_repeat_searches(api, tmp_path):
    run(api, tmp_path, apply=False)
    first = len(api.searches)
    run(api, tmp_path, apply=False)
    assert len(api.searches) == first


def test_undo_removes_only_what_the_run_added(api, tmp_path):
    api.liked = [RHAPSODY.uri]
    run(api, tmp_path, apply=True)
    record = RunRecord.latest(tmp_path / "runs")
    undo(api, record)
    assert api.liked == [RHAPSODY.uri]
    assert RunRecord.latest(tmp_path / "runs") is None


def test_undo_removes_a_created_playlist(api, tmp_path):
    run(api, tmp_path, apply=True, liked=False, playlist_name="Mix")
    undo(api, RunRecord.latest(tmp_path / "runs"))
    assert api.unfollowed == ["pl1"]


def test_undo_on_existing_playlist_removes_only_added_items(api, tmp_path):
    api.playlists["mine"] = {"name": "Mix", "uris": ["spotify:track:keep", RHAPSODY.uri]}
    run(api, tmp_path, apply=True, liked=False, playlist_name="Mix")
    assert api.playlists["mine"]["uris"] == ["spotify:track:keep", RHAPSODY.uri, LUCKY.uri]
    undo(api, RunRecord.latest(tmp_path / "runs"))
    assert api.playlists["mine"]["uris"] == ["spotify:track:keep", RHAPSODY.uri]
    assert api.unfollowed == []


def test_report_lists_review_items_and_escapes_text(api, tmp_path):
    result = run(api, tmp_path, apply=False)
    page = report.render(result.results, result.outcomes, False, URL)
    assert "Needs review" in page and "Cover Band" in page
    assert "Preview only" in page
    evil = Video("x", "<script>alert(1)</script>", None)
    page = report.render([sync([evil], URL, api, SearchCache(tmp_path / "c2.json"), liked=False,
                               playlist_name=None, apply=False, runs_dir=tmp_path).results[0]], [], False, URL)
    assert "<script>" not in page
