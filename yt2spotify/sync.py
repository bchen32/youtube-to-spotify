"""
The main flow: match every video, then add the matches to each target
(Liked Songs and/or a playlist), skipping songs already there, including
the same song saved under another Spotify release (releases.py).

In preview mode (apply=False) nothing on Spotify is changed: the same
matching and duplicate checks run, and the outcome says what would be added.
"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

from yt2spotify.matching import REASON_UNAVAILABLE, closest, find_match
from yt2spotify.models import Correction, MatchResult, Source, Status, Track, Video
from yt2spotify.releases import ReleaseIndex
from yt2spotify.spotify import LIBRARY_BATCH, PLAYLIST_BATCH, SpotifyApi
from yt2spotify.storage import RunRecord, SearchCache
from yt2spotify.titles import is_unavailable, search_query

LIKED_LABEL = "Liked Songs"
PLAYLIST_DESCRIPTION = "Copied from a YouTube playlist."
PROGRESS_EVERY = 25

STATUS_ALREADY = "already there"
STATUS_OTHER_RELEASE = "already there (another release)"
STATUS_ADDED = "added"
STATUS_WILL_ADD = "will be added"


@dataclass(frozen=True)
class TargetOutcome:
    label: str
    already: frozenset[str]
    other_release: frozenset[str]
    to_add: tuple[str, ...]
    applied: bool

    def has(self, uri: str) -> bool:
        return uri in self.already or uri in self.other_release

    def status(self, uri: str) -> str:
        if uri in self.already:
            return STATUS_ALREADY
        if uri in self.other_release:
            return STATUS_OTHER_RELEASE
        return STATUS_ADDED if self.applied else STATUS_WILL_ADD


@dataclass(frozen=True)
class SyncResult:
    results: list[MatchResult]
    outcomes: list[TargetOutcome]
    record: RunRecord | None


Search = Callable[[str], list[Track]]


def _from_correction(video: Video, correction: Correction) -> MatchResult:
    status = Status.MATCHED if correction.track else Status.SKIPPED
    return MatchResult(video, status, correction.track, correction.reason, Source.CORRECTION)


def match_video(video: Video, search: Search, corrections: dict[str, Correction]) -> MatchResult:
    """A correction, when there is one, decides the video without searching Spotify."""
    if video.video_id in corrections:
        return _from_correction(video, corrections[video.video_id])
    if is_unavailable(video):
        return MatchResult(video, Status.REVIEW, None, REASON_UNAVAILABLE)
    results = search(search_query(video))
    track = find_match(video, results)
    if track:
        return MatchResult(video, Status.MATCHED, track, candidates=tuple(results))
    near, reason = closest(video, results)
    return MatchResult(video, Status.REVIEW, near, reason, candidates=tuple(results))


def match_videos(videos: list[Video], search: Search, corrections: dict[str, Correction]) -> list[MatchResult]:
    results = []
    for done, video in enumerate(videos, start=1):
        results.append(match_video(video, search, corrections))
        if done % PROGRESS_EVERY == 0 or done == len(videos):
            print(f"Checked {done}/{len(videos)} videos")
    return results


def matched_tracks(results: list[MatchResult]) -> list[Track]:
    """Matched tracks in playlist order, each once (two videos can be the same track)."""
    return list({r.track.uri: r.track for r in results if r.status is Status.MATCHED}.values())


def _outcome(label: str, tracks: list[Track], existing: list[Track], applied: bool) -> TargetOutcome:
    """
    Split tracks into: already there, already there as another release, and to add.
    Tracks accepted for adding join the index, so two releases of one song in the
    YouTube playlist are added once.
    """
    existing_uris = {t.uri for t in existing}
    index = ReleaseIndex(existing)
    already, other_release, to_add = set(), set(), []
    for track in tracks:
        if track.uri in existing_uris:
            already.add(track.uri)
        elif track in index:
            other_release.add(track.uri)
        else:
            to_add.append(track.uri)
            index.add(track)
    return TargetOutcome(label, frozenset(already), frozenset(other_release), tuple(to_add), applied)


def sync_liked(api: SpotifyApi, tracks: list[Track], record: RunRecord | None) -> TargetOutcome:
    outcome = _outcome(LIKED_LABEL, tracks, api.liked_tracks(), bool(record))
    if record:
        for chunk in batched(outcome.to_add, LIBRARY_BATCH):
            api.save_to_library(chunk)
            record.add_liked(list(chunk))
    return outcome


def sync_playlist(api: SpotifyApi, name: str, tracks: list[Track], record: RunRecord | None) -> TargetOutcome:
    playlist_id = api.find_own_playlist(name)
    existing = api.playlist_tracks(playlist_id) if playlist_id else []
    outcome = _outcome(f'Playlist "{name}"', tracks, existing, bool(record))
    if record and outcome.to_add:
        created = playlist_id is None
        playlist_id = playlist_id or api.create_playlist(name, PLAYLIST_DESCRIPTION)
        record.set_playlist(playlist_id, name, created)
        for chunk in batched(outcome.to_add, PLAYLIST_BATCH):
            api.add_to_playlist(playlist_id, chunk)
            record.add_playlist_items(list(chunk))
    return outcome


def sync(
    videos: list[Video],
    youtube_url: str,
    api: SpotifyApi,
    cache: SearchCache,
    *,
    liked: bool,
    playlist_name: str | None,
    apply: bool,
    runs_dir: Path,
    corrections: dict[str, Correction],
) -> SyncResult:
    try:
        results = match_videos(videos, lambda q: cache.search(q, api.search_tracks), corrections)
    finally:
        cache.save()
    tracks = matched_tracks(results)
    record = RunRecord.start(runs_dir, youtube_url) if apply else None
    outcomes = []
    if liked:
        outcomes.append(sync_liked(api, tracks, record))
    if playlist_name:
        outcomes.append(sync_playlist(api, playlist_name, tracks, record))
    return SyncResult(results, outcomes, record)


def undo(api: SpotifyApi, record: RunRecord) -> None:
    """Remove exactly what the run added. A playlist the run created is removed entirely."""
    api.remove_from_library(record.data["liked"])
    playlist = record.data["playlist"]
    if playlist and playlist["created"]:
        api.unfollow_playlist(playlist["id"])
    elif playlist:
        api.remove_from_playlist(playlist["id"], playlist["uris"])
    record.mark_undone()
