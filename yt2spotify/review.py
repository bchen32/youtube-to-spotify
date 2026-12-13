"""
The review file: the songs a person or a Claude session should decide, in a
form that is easy to read and to copy tracks from into the corrections file.

- Songs the rules could not match are listed with every Spotify result found.
- With include_matched, songs the rules did match are listed too, with the
  track the rules picked, so the rules' choices can be double-checked.

Songs that already have a correction, and deleted or private videos, are left
out. The file format and how to act on it are described in the README section
"Reviewing with Claude".
"""

from pathlib import Path

from yt2spotify.matching import REASON_UNAVAILABLE
from yt2spotify.models import MatchResult, Source, Status
from yt2spotify.storage import write_json

STATUS_NEEDS_REVIEW = "needs review"
STATUS_MATCHED_BY_RULES = "matched by rules"
ABOUT = (
    "Songs to decide. For each, add an entry to the corrections file keyed by video_id: "
    '{"youtube_title": ..., "track": <one track copied from spotify_results or rules_pick, '
    'or null to skip>, "reason": ...}. Leave correct rule matches out. See README, '
    '"Reviewing with Claude".'
)


def _base(result: MatchResult, status: str) -> dict:
    video = result.video
    return {"video_id": video.video_id, "youtube_title": video.title, "channel": video.channel,
            "youtube_url": video.url, "status": status}


def _needs_review(result: MatchResult) -> dict:
    return {**_base(result, STATUS_NEEDS_REVIEW), "why_not_matched": result.reason,
            "spotify_results": [t.to_dict() for t in result.candidates]}


def _matched(result: MatchResult) -> dict:
    return {**_base(result, STATUS_MATCHED_BY_RULES), "rules_pick": result.track.to_dict()}


def entries(results: list[MatchResult], include_matched: bool) -> list[dict]:
    found = []
    for r in results:
        if r.source is Source.CORRECTION or r.reason == REASON_UNAVAILABLE:
            continue
        if r.status is Status.REVIEW:
            found.append(_needs_review(r))
        elif include_matched and r.status is Status.MATCHED:
            found.append(_matched(r))
    return found


def write(path: Path, results: list[MatchResult], include_matched: bool, corrections_path: Path) -> int:
    """Write the review file and return how many songs it lists."""
    songs = entries(results, include_matched)
    write_json(path, {"about": ABOUT, "corrections_file": str(corrections_path), "songs": songs})
    return len(songs)
