"""
Build the Spotify search query for a YouTube video.

YouTube titles follow no fixed format, so the title is read as likely
(artist, song title) pairs and the most reliable one becomes the query. A
wrong reading only makes the search less precise: matching (matching.py)
checks every result against the whole title, not against this reading.
"""

import re

from yt2spotify.models import SongGuess, Video
from yt2spotify.text import DASH_SEPARATOR, strip_featuring, strip_noise

# Auto-generated "Artist - Topic" channels upload official audio whose video
# title is exactly the song title, so they give the most reliable reading.
TOPIC_SUFFIX = " - Topic"
CHANNEL_SUFFIXES = (TOPIC_SUFFIX, "VEVO", " Official")

# Titles of playlist entries YouTube no longer serves (some come back with no title at all).
UNAVAILABLE_TITLES = frozenset({"[Deleted video]", "[Private video]"})

# 'Artist "Song"' style titles.
_QUOTED_SONG = re.compile(r'^(?P<artist>[^"\u201c]+?)\s*["\u201c](?P<title>[^"\u201d]+)["\u201d]')
_QUOTE_CHARACTERS = re.compile(r'["\u201c\u201d]')

# Text after " | " is context ("| Worlds 2018 - League of Legends",
# "| Ministry of Sound"), not part of the artist or title.
_CONTEXT_SEPARATOR = " | "


def is_unavailable(video: Video) -> bool:
    return not video.title.strip() or video.title in UNAVAILABLE_TITLES


def channel_artist(channel: str | None) -> str:
    name = (channel or "").strip()
    for suffix in CHANNEL_SUFFIXES:
        name = name.removesuffix(suffix)
    return name.strip()


def guesses(video: Video) -> list[SongGuess]:
    """Possible readings of the video, most reliable first, without repeats."""
    title = strip_noise(video.title.split(_CONTEXT_SEPARATOR, 1)[0])
    channel = channel_artist(video.channel)
    found: list[SongGuess] = []

    if (video.channel or "").endswith(TOPIC_SUFFIX):
        found.append(SongGuess(channel, title))

    dashed = DASH_SEPARATOR.split(title, maxsplit=1)
    quoted = _QUOTED_SONG.match(title)
    if len(dashed) == 2:
        left, right = (part.strip() for part in dashed)
        found += [SongGuess(left, right), SongGuess(right, left)]
    elif quoted:
        found.append(SongGuess(quoted["artist"].strip(), quoted["title"].strip()))
    else:
        found.append(SongGuess(channel, title))

    usable = [g for g in found if g.artist and g.title]
    return list(dict.fromkeys(usable))


def search_query(video: Video) -> str:
    """
    One plain-words search per video, built from its top reading (or, with
    none, from its cleaned title).

    Plain words cover both orientations of an "A - B" title at once. One
    search per video keeps large playlists within Spotify's usage quota; a
    narrower second search was measured to add no matches.
    """
    readings = guesses(video)
    if not readings:
        return _QUOTE_CHARACTERS.sub("", strip_featuring(strip_noise(video.title)))
    top = readings[0]
    return _QUOTE_CHARACTERS.sub("", f"{strip_featuring(top.artist)} {strip_featuring(top.title)}")
