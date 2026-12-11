"""
Plain data types shared by every part of the tool.

Nothing here talks to YouTube, Spotify, or the disk.
"""

from dataclasses import dataclass
from enum import Enum

YOUTUBE_WATCH_URL = "https://www.youtube.com/watch?v={video_id}"
SPOTIFY_TRACK_URL = "https://open.spotify.com/track/{track_id}"
SPOTIFY_URI_PREFIX = "spotify:track:"


@dataclass(frozen=True)
class Video:
    video_id: str
    title: str
    channel: str | None

    @property
    def url(self) -> str:
        return YOUTUBE_WATCH_URL.format(video_id=self.video_id)


@dataclass(frozen=True)
class SongGuess:
    """One reading of a video as (artist, song title)."""

    artist: str
    title: str


@dataclass(frozen=True)
class Track:
    uri: str
    name: str
    artists: tuple[str, ...]

    @property
    def url(self) -> str:
        return SPOTIFY_TRACK_URL.format(track_id=self.uri.removeprefix(SPOTIFY_URI_PREFIX))

    @property
    def label(self) -> str:
        return f"{', '.join(self.artists)} - {self.name}"

    def to_dict(self) -> dict:
        return {"uri": self.uri, "name": self.name, "artists": list(self.artists)}

    @classmethod
    def from_dict(cls, data: dict) -> "Track":
        return cls(uri=data["uri"], name=data["name"], artists=tuple(data["artists"]))


class Status(Enum):
    MATCHED = "matched"
    REVIEW = "review"


@dataclass(frozen=True)
class MatchResult:
    """
    The outcome for one video.

    For MATCHED, `track` is the confident match. For REVIEW, `track` is the
    closest Spotify result (or None) and `reason` says why it was not accepted.
    """

    video: Video
    status: Status
    track: Track | None
    reason: str = ""
