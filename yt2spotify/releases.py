"""
When two Spotify tracks are the same song.

Spotify often lists one recording several times (as a single, on an album,
on a compilation), each with its own track id. Two tracks count as the same
song when their full titles match once decoration ("Radio Edit", "feat. X")
is removed, and they share at least one artist. Version text such as
"- Ekali Remix" or "(Live)" is kept, so different versions never count as
the same song.
"""

import re

from yt2spotify.models import Track
from yt2spotify.text import DASH_SEPARATOR, strip_featuring, strip_noise, tokens

_BRACKET = re.compile(r"[\(\[\{][^\)\]\}]*[\)\]\}]")


def full_title(name: str) -> tuple[str, ...]:
    """A track name without decoration, but with any version kept."""
    return tuple(tokens(strip_featuring(strip_noise(name))))


def base_title(name: str) -> tuple[str, ...]:
    """A track name without any version or credit text: what all versions of a song share."""
    main = DASH_SEPARATOR.split(strip_featuring(name), maxsplit=1)[0]
    return tuple(tokens(_BRACKET.sub(" ", main)))


def artist_keys(track: Track) -> set[str]:
    return {"".join(tokens(a)) for a in track.artists} - {""}


class ReleaseIndex:
    """Tracks already present, looked up by song rather than by Spotify id."""

    def __init__(self, tracks: list[Track] = ()):
        self._artists_by_title: dict[tuple[str, ...], list[set[str]]] = {}
        for track in tracks:
            self.add(track)

    def add(self, track: Track) -> None:
        self._artists_by_title.setdefault(full_title(track.name), []).append(artist_keys(track))

    def __contains__(self, track: Track) -> bool:
        keys = artist_keys(track)
        return any(keys & other for other in self._artists_by_title.get(full_title(track.name), []))
