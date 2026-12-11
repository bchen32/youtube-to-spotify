"""
Strict matching of Spotify search results against readings of a video.

A track is accepted only when its cleaned title equals the reading's cleaned
title AND one of its artists equals the reading's artist. Anything less is
sent to human review rather than guessed, because a wrong song silently added
is worse than a right song left for a person to add by hand.
"""

import re

from yt2spotify.models import SongGuess, Track
from yt2spotify.text import normalize, strip_featuring, title_key

# Separators between several artists in one credit, e.g. "A & B", "A x B",
# "A with B".
_ARTIST_SEPARATOR = re.compile(
    r"\s*(?:,|&|/|\+|\bx\b|\band\b|\bwith\b|\bvs\.?|\bfeat\.?|\bft\.?|\bfeaturing\b)\s*",
    re.IGNORECASE,
)
# A bracketed note after an artist name, e.g. "Kx5 (Deadmau5 & Kaskade)".
_BRACKETED_NOTE = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")

REASON_UNAVAILABLE = "YouTube video is deleted or private"
REASON_NO_READING = "could not read an artist and title from the video"
REASON_NO_RESULTS = "no Spotify results"
REASON_ARTIST_DIFFERS = "title matches, but the artist differs (maybe a cover)"
REASON_TITLE_DIFFERS = "artist matches, but the title differs (maybe live, remix, or another song)"
REASON_NO_CLOSE_RESULT = "no close Spotify result"


def _artist_keys(name: str) -> set[str]:
    """Equality keys for an artist name, with and without spaces."""
    key = normalize(name)
    return {key, key.replace(" ", "")} - {""}


def guess_artist_keys(artist: str) -> set[str]:
    """Keys for the whole credit and for its first-named artist."""
    credit = _BRACKETED_NOTE.sub("", strip_featuring(artist))
    first = _ARTIST_SEPARATOR.split(credit, maxsplit=1)[0]
    return _artist_keys(credit) | _artist_keys(first)


def artist_matches(guess: SongGuess, track: Track) -> bool:
    track_keys = set().union(*(_artist_keys(a) for a in track.artists))
    return bool(guess_artist_keys(guess.artist) & track_keys)


def title_matches(guess: SongGuess, track: Track) -> bool:
    key = title_key(guess.title)
    return bool(key) and key == title_key(track.name)


def is_match(guess: SongGuess, track: Track) -> bool:
    return title_matches(guess, track) and artist_matches(guess, track)


def find_match(readings: list[SongGuess], tracks: list[Track]) -> Track | None:
    """The first track (in Spotify's ranking) that strictly matches any reading."""
    return next((t for t in tracks for g in readings if is_match(g, t)), None)


def closest(readings: list[SongGuess], tracks: list[Track]) -> tuple[Track | None, str]:
    """For a video with no match: the nearest result to show a person, and why it failed."""
    if not tracks:
        return None, REASON_NO_RESULTS
    checks = ((title_matches, REASON_ARTIST_DIFFERS), (artist_matches, REASON_TITLE_DIFFERS))
    for check, reason in checks:
        near = next((t for t in tracks for g in readings if check(g, t)), None)
        if near:
            return near, reason
    return tracks[0], REASON_NO_CLOSE_RESULT
