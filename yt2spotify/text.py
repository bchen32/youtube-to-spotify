"""
Text cleanup shared by title parsing and matching.

The same rules are applied to YouTube titles and Spotify track names, so two
names that differ only by decoration ("(Official Video)", "- Remastered 2011",
"feat. X", accents, punctuation) compare equal, while names that differ in
substance ("(Live)", "(Acoustic Version)", "(Taylor's Version)") do not.
"""

import re
import unicodedata

# Words that only decorate a title. A bracketed part or a " - " suffix is
# dropped when every word in it is one of these (or a number, such as a year).
# Words that change which recording it is (live, remix, acoustic, cover,
# instrumental, sped up, ...) are deliberately absent, so those parts are kept
# and must agree on both sides.
NOISE_WORDS = frozenset({
    "official", "video", "music", "audio", "lyric", "lyrics", "hd", "hq", "4k",
    "visualizer", "visualiser", "mv", "m", "v", "explicit", "clean", "remaster",
    "remastered", "radio", "edit", "single", "album", "version", "mono",
    "stereo", "color", "coded", "with", "promo", "restored", "upscaled", "uhd",
    "720p", "1080p", "60fps", "premiere", "free", "release", "static",
    "animation", "animated",
})

# A "From <movie / show / game>" credit names where a song appeared, not a
# different recording, e.g. 'Zero - From the Original Motion Picture "..."'.
# It must mention a quoted name or a kind of work, so a song actually titled
# "From Me to You" is left alone.
_SOURCE_CREDIT = re.compile(
    r"^\s*from\b.*(?:[\"\u201c]|motion picture|soundtrack|film|movie|series|musical|game)",
    re.IGNORECASE,
)

# A space-separated dash: the usual "Artist - Title" separator. Unicode dashes
# are written as escapes so the pattern is unambiguous to read.
DASH_SEPARATOR = re.compile(r"\s+[-\u2013\u2014]\s+")

_BRACKETED = re.compile(r"\s*[\(\[\{\u3010]([^\)\]\}\u3011]*)[\)\]\}\u3011]")
_BRACKETED_FEATURING = re.compile(
    r"\s*[\(\[]\s*(?:feat|ft|featuring|with)\b[^\)\]]*[\)\]]", re.IGNORECASE
)
_TRAILING_FEATURING = re.compile(r"\s+\b(?:feat\.?|ft\.|featuring)\s.*$", re.IGNORECASE)
_WORD = re.compile(r"\w+")
_NOT_ALPHANUMERIC = re.compile(r"[^0-9a-z]+")
_APOSTROPHES = re.compile(r"['\u2019`]")
_LEADING_THE = "the "


def is_noise(segment: str) -> bool:
    if _SOURCE_CREDIT.match(segment):
        return True
    words = _WORD.findall(segment.casefold())
    meaningful = [w for w in words if not w.isdigit()]
    return bool(meaningful) and all(w in NOISE_WORDS for w in meaningful)


def strip_noise(title: str) -> str:
    """Remove decorative bracketed parts and decorative " - ..." suffixes."""
    title = _BRACKETED.sub(lambda m: "" if is_noise(m.group(1)) else m.group(0), title)
    parts = DASH_SEPARATOR.split(title)
    while len(parts) > 1 and is_noise(parts[-1]):
        parts.pop()
    return " - ".join(parts).strip()


def strip_featuring(text: str) -> str:
    """Remove "(feat. X)", "(with X)" and a trailing "ft. X"."""
    text = _BRACKETED_FEATURING.sub("", text)
    return _TRAILING_FEATURING.sub("", text).strip()


def normalize(text: str) -> str:
    """Lowercase, drop accents and punctuation, and collapse spaces."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    lowered = without_accents.casefold().replace("&", " and ")
    lowered = _APOSTROPHES.sub("", lowered)
    collapsed = _NOT_ALPHANUMERIC.sub(" ", lowered).strip()
    return collapsed.removeprefix(_LEADING_THE)


def title_key(title: str) -> str:
    """The form of a song title used for equality checks."""
    return normalize(strip_featuring(strip_noise(title)))
