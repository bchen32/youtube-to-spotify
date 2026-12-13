"""
The main flow: match every video, then add the matches to each target
(Liked Songs and/or a playlist), skipping songs already there.

In preview mode (apply=False) nothing on Spotify is changed: the same
matching and duplicate checks run, and the outcome says what would be added.
"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

from yt2spotify.matching import REASON_UNAVAILABLE, closest, find_match
from yt2spotify.models import Correction, MatchResult, Source, Status, Track, Video
from yt2spotify.spotify import LIBRARY_BATCH, PLAYLIST_BATCH, SpotifyApi
from yt2spotify.storage import RunRecord, SearchCache
from yt2spotify.titles import is_unavailable, search_query

LIKED_LABEL = "Liked Songs"
PLAYLIST_DESCRIPTION = "Copied from a YouTube playlist."
PROGRESS_EVERY = 25

STATUS_ALREADY = "already there"
STATUS_ADDED = "added"
STATUS_WILL_ADD = "will be added"


@dataclass(frozen=True)
class TargetOutcome:
    label: str
    already: frozenset[str]
    to_add: tuple[str, ...]
    applied: bool

    def status(self, uri: str) -> str:
        if uri in self.already:
            return STATUS_ALREADY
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


def matched_uris(results: list[MatchResult]) -> list[str]:
    """Matched track URIs in playlist order, each once (two videos can be the same song)."""
    return list(dict.fromkeys(r.track.uri for r in results if r.status is Status.MATCHED))


def _outcome(label: str, uris: list[str], already: set[str], applied: bool) -> TargetOutcome:
    to_add = tuple(u for u in uris if u not in already)
    return TargetOutcome(label, frozenset(already & set(uris)), to_add, applied)


def sync_liked(api: SpotifyApi, uris: list[str], record: RunRecord | None) -> TargetOutcome:
    present = api.library_contains(uris)
    outcome = _outcome(LIKED_LABEL, uris, {u for u, p in zip(uris, present) if p}, bool(record))
    if record:
        for chunk in batched(outcome.to_add, LIBRARY_BATCH):
            api.save_to_library(chunk)
            record.add_liked(list(chunk))
    return outcome


def sync_playlist(api: SpotifyApi, name: str, uris: list[str], record: RunRecord | None) -> TargetOutcome:
    playlist_id = api.find_own_playlist(name)
    already = api.playlist_item_uris(playlist_id) if playlist_id else set()
    outcome = _outcome(f'Playlist "{name}"', uris, already, bool(record))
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
    uris = matched_uris(results)
    record = RunRecord.start(runs_dir, youtube_url) if apply else None
    outcomes = []
    if liked:
        outcomes.append(sync_liked(api, uris, record))
    if playlist_name:
        outcomes.append(sync_playlist(api, playlist_name, uris, record))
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
