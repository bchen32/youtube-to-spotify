import json

import pytest

from yt2spotify import report, review
from yt2spotify.matching import REASON_UNAVAILABLE
from yt2spotify.models import Correction, Source, Status, Video
from yt2spotify.storage import CorrectionsError, RunRecord, SearchCache, load_corrections
from yt2spotify.sync import STATUS_ADDED, STATUS_ALREADY, STATUS_OTHER_RELEASE, STATUS_WILL_ADD, sync, undo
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


def run(api, tmp_path, *, apply, liked=True, playlist_name=None, corrections=None, videos=VIDEOS):
    cache = SearchCache(tmp_path / "cache.json")
    return sync(videos, URL, api, cache, liked=liked, playlist_name=playlist_name,
                apply=apply, runs_dir=tmp_path / "runs", corrections=corrections or {})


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
    page = report.render(run(api, tmp_path, apply=False, liked=False, videos=[evil]).results, [], False, URL)
    assert "<script>" not in page


def test_report_puts_songs_already_everywhere_last(api, tmp_path):
    api.liked = [RHAPSODY.uri]
    result = run(api, tmp_path, apply=False)
    page = report.render(result.results, result.outcomes, False, URL)
    matched, already = page.split("<h2>Matched</h2>")[1].split("<h2>Already there</h2>")
    assert "Get Lucky" in matched and "Bohemian Rhapsody" not in matched
    assert "Bohemian Rhapsody" in already and "Get Lucky" not in already


REAL_HALO = track("Beyonce", "Halo", "real-halo")


def test_corrections_override_rules_and_skip_search(api, tmp_path):
    corrections = {"v3": Correction(REAL_HALO, "the cover was wrong"), "v1": Correction(None, "not wanted")}
    result = run(api, tmp_path, apply=False, corrections=corrections)
    by_id = {r.video.video_id: r for r in result.results}
    assert by_id["v3"].status is Status.MATCHED and by_id["v3"].source is Source.CORRECTION
    assert by_id["v1"].status is Status.SKIPPED
    assert "Beyonce Halo" not in api.searches
    assert result.outcomes[0].to_add == (RHAPSODY.uri, REAL_HALO.uri, LUCKY.uri)  # v5 is Get Lucky again


def test_load_corrections(tmp_path):
    path = tmp_path / "corrections.json"
    assert load_corrections(path) == {}
    path.write_text(json.dumps({
        "v3": {"youtube_title": "Beyonce - Halo", "track": REAL_HALO.to_dict(), "reason": "r"},
        "v1": {"track": None, "reason": "skip"},
    }))
    loaded = load_corrections(path)
    assert loaded["v3"] == Correction(REAL_HALO, "r") and loaded["v1"] == Correction(None, "skip")


@pytest.mark.parametrize("content", [
    "not json", "[]", json.dumps({"v1": {"reason": "no track key"}}),
    json.dumps({"v1": {"track": {"uri": "not-a-uri", "name": "x", "artists": []}}}),
])
def test_bad_corrections_are_rejected(tmp_path, content):
    path = tmp_path / "corrections.json"
    path.write_text(content)
    with pytest.raises(CorrectionsError):
        load_corrections(path)


def test_review_file_lists_unmatched_and_optionally_rule_matches(api, tmp_path):
    results = run(api, tmp_path, apply=False, corrections={"v5": Correction(None, "dupe")}).results
    unmatched = review.entries(results, include_matched=False)
    assert [e["video_id"] for e in unmatched] == ["v3"]  # v4 is deleted, v5 corrected
    assert unmatched[0]["spotify_results"] == [COVER.to_dict()]
    everything = review.entries(results, include_matched=True)
    assert [e["video_id"] for e in everything] == ["v1", "v2", "v3"]
    assert everything[0]["rules_pick"] == LUCKY.to_dict()
    count = review.write(tmp_path / "review.json", results, True, tmp_path / "corrections.json")
    assert count == 3 and len(json.loads((tmp_path / "review.json").read_text())["songs"]) == 3


def test_report_shows_corrections(api, tmp_path):
    corrections = {"v3": Correction(REAL_HALO, "picked the original"), "v1": Correction(None, "not wanted")}
    result = run(api, tmp_path, apply=False, corrections=corrections)
    page = report.render(result.results, result.outcomes, False, URL)
    section = page.split("<h2>Corrections</h2>")[1].split("<h2>")[0]
    assert "picked the original" in section and "not wanted" in section and "skipped" in section


def test_same_song_under_another_release_is_not_added(api, tmp_path):
    album_copy = track("Queen", "Bohemian Rhapsody - Remastered 2011", "album-copy")
    api.tracks_by_uri[album_copy.uri] = album_copy
    api.liked = [album_copy.uri]
    outcome = run(api, tmp_path, apply=True).outcomes[0]
    assert outcome.status(RHAPSODY.uri) == STATUS_OTHER_RELEASE
    assert RHAPSODY.uri not in api.liked and LUCKY.uri in api.liked


def test_two_releases_in_the_youtube_playlist_are_added_once(api, tmp_path):
    single = track("Daft Punk", "Get Lucky - Radio Edit", "lucky-single")
    corrections = {"v9": Correction(single, "the single")}
    videos = VIDEOS[:1] + [Video("v9", "Get Lucky (single)", None)]
    outcome = run(api, tmp_path, apply=False, videos=videos, corrections=corrections).outcomes[0]
    assert outcome.to_add == (LUCKY.uri,)
    assert outcome.status(single.uri) == STATUS_OTHER_RELEASE
