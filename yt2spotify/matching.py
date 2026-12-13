"""
Strict matching of a Spotify track against a YouTube video's title.

Rather than trying to split a free-form YouTube title into artist and song,
each Spotify result is checked against the whole title. A track is accepted
only when all of these hold:

1. Its song title appears in the YouTube title, as whole words in order.
2. One of its artists appears in the YouTube title (or its featured-artist
   credits), or is the channel name.
3. Words that mark a different recording (remix, live, acoustic, cover, ...)
   appear on both sides or on neither.
4. Every word outside brackets in the YouTube title is accounted for: it is
   part of the title, an artist, a joining word ("x", "and", "ft."), or
   decoration ("Official Video"). Extra words inside brackets, such as
   "[Monstercat Release]", are allowed.

Anything less is sent to human review rather than guessed, because a wrong
song silently added is worse than a right song left for a person to add.
"""

import re
from dataclasses import dataclass

from yt2spotify.models import Track, Video
from yt2spotify.text import NOISE_WORDS, split_featuring, strip_featuring, strip_noise, tokens
from yt2spotify.titles import channel_artist

# Words that mean a different recording of a song. Decorative versions
# ("Single Version", "Radio Edit", "Remastered") are removed by strip_noise
# before this check, so any of these that remain are meaningful.
VERSION_WORDS = frozenset({
    "remix", "remixed", "mix", "live", "acoustic", "cover", "instrumental",
    "sped", "slowed", "nightcore", "vip", "mashup", "flip", "bootleg", "rework",
    "remake", "extended", "version", "ver", "demo", "karaoke", "reprise",
    "part", "pt", "recrank", "unplugged", "orchestral", "piano",
})

# Words that join names in a credit ("A x B", "A and B", "A ft. B").
JOINING_WORDS = frozenset({"feat", "ft", "featuring", "with", "w", "x", "and", "vs", "by"})

# Text after " | " or " // " is context ("| Worlds 2018 - League of Legends").
_CONTEXT_SEPARATOR = re.compile(r"\s+(?:\||//)\s+")
_BRACKET = re.compile(r"[\(\[\{\u3010][^\)\]\}\u3011]*[\)\]\}\u3011]")

REASON_UNAVAILABLE = "YouTube video is deleted or private"
REASON_NO_RESULTS = "no Spotify results"
REASON_EXTRA_WORDS = "the YouTube title has words the Spotify track lacks (maybe a different song)"
REASON_VERSION_DIFFERS = "different version (remix, live, cover, ...)"
REASON_ARTIST_DIFFERS = "title matches, but the artist differs (maybe a cover)"
REASON_TITLE_DIFFERS = "artist matches, but the title differs"
REASON_NO_CLOSE_RESULT = "no close Spotify result"

# For a video with no match, the result shown to a person is the one that
# came closest, in this order.
_NEARNESS = (REASON_EXTRA_WORDS, REASON_VERSION_DIFFERS, REASON_ARTIST_DIFFERS,
             REASON_TITLE_DIFFERS, REASON_NO_CLOSE_RESULT)


@dataclass(frozen=True)
class Word:
    text: str
    loose: bool  # inside brackets or after a context separator: may be left unexplained


@dataclass(frozen=True)
class VideoText:
    """A video title prepared once for checking against many tracks."""

    words: tuple[Word, ...]
    credit_words: tuple[str, ...]
    channel: tuple[str, ...]

    @classmethod
    def of(cls, video: Video) -> "VideoText":
        parts = _CONTEXT_SEPARATOR.split(video.title, maxsplit=1)
        main, credits = split_featuring(strip_noise(parts[0]))
        words: list[Word] = []
        position = 0
        for bracket in _BRACKET.finditer(main):
            words += [Word(w, False) for w in tokens(main[position:bracket.start()])]
            words += [Word(w, True) for w in tokens(bracket.group())]
            position = bracket.end()
        words += [Word(w, False) for w in tokens(main[position:])]
        words += [Word(w, True) for w in tokens(parts[1] if len(parts) > 1 else "")]
        return cls(tuple(words), tuple(tokens(credits)), tuple(tokens(channel_artist(video.channel))))


def _find(words: list[str], span: list[str], used: list[bool] | None = None) -> int | None:
    """Start of the first unused run of `span` in `words`."""
    for start in range(len(words) - len(span) + 1):
        window = range(start, start + len(span))
        if all(words[i] == span[k] and not (used and used[i]) for k, i in enumerate(window)):
            return start
    return None


def _take(text: VideoText, used: list[bool], span: list[str]) -> bool:
    start = _find([w.text for w in text.words], span, used) if span else None
    if start is None:
        return False
    for i in range(start, start + len(span)):
        used[i] = True
    return True


def _take_artist(text: VideoText, used: list[bool], artist: str) -> bool:
    name = tokens(artist)
    if not name:
        return False
    compact = ["".join(name)]
    found = False
    while _take(text, used, name) or (len(name) > 1 and _take(text, used, compact)):
        found = True
    in_credits = _find(list(text.credit_words), name) is not None
    is_channel = "".join(text.channel) == compact[0]
    return found or in_credits or is_channel


def _version_words(words) -> set[str]:
    return {w for w in words if w in VERSION_WORDS}


def check(text: VideoText, track: Track) -> str | None:
    """None if the track strictly matches the video, else the reason it does not."""
    used = [False] * len(text.words)
    title = tokens(strip_featuring(strip_noise(track.name)))
    title_found = _take(text, used, title)
    artist_found = any([_take_artist(text, used, a) for a in track.artists])
    if not title_found:
        return REASON_TITLE_DIFFERS if artist_found else REASON_NO_CLOSE_RESULT
    if not artist_found:
        return REASON_ARTIST_DIFFERS
    if _version_words(w.text for w in text.words) != _version_words(tokens(strip_noise(track.name))):
        return REASON_VERSION_DIFFERS
    unexplained = [
        w.text for w, u in zip(text.words, used)
        if not (u or w.loose or w.text in JOINING_WORDS or w.text in NOISE_WORDS or w.text.isdigit())
    ]
    return REASON_EXTRA_WORDS if unexplained else None


def find_match(video: Video, tracks: list[Track]) -> Track | None:
    """The first track (in Spotify's ranking) that strictly matches the video."""
    text = VideoText.of(video)
    return next((t for t in tracks if check(text, t) is None), None)


def closest(video: Video, tracks: list[Track]) -> tuple[Track | None, str]:
    """For a video with no match: the nearest result to show a person, and why it failed."""
    if not tracks:
        return None, REASON_NO_RESULTS
    text = VideoText.of(video)
    reasons = [(check(text, t), t) for t in tracks]
    for reason in _NEARNESS:
        near = next((t for r, t in reasons if r == reason), None)
        if near:
            return near, reason
    return tracks[0], REASON_NO_CLOSE_RESULT
