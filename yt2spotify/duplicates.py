"""
Find near-duplicates across Liked Songs and the songs about to be added:
the same song in more than one version (original and remix, album and radio
edit, studio and live) or the same song saved twice under different tracks.

Two tracks are grouped when their base titles are the same and they share at
least one artist. The base title drops everything that names a version:
bracketed parts, " - ..." suffixes and featured-artist credits. So
"Floating (feat. Khalid) - Ekali Remix" and "Floating" by Alina Baraz are one
group, while two unrelated songs both called "Home" by different artists are
not.

The result is a page for a person to decide which versions to keep; nothing
is removed or skipped automatically.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from html import escape
from pathlib import Path

from yt2spotify.models import Track
from yt2spotify.report import STYLE, link, row, table
from yt2spotify.text import DASH_SEPARATOR, strip_featuring, strip_noise, tokens

STATUS_LIKED = "in Liked Songs"
STATUS_ADDING = "will be added"
STATUS_ADDED = "just added"

_BRACKET = re.compile(r"[\(\[\{][^\)\]\}]*[\)\]\}]")


@dataclass(frozen=True)
class Entry:
    track: Track
    status: str


def base_title(name: str) -> tuple[str, ...]:
    """A track name without any version or credit text, as comparison words."""
    main = DASH_SEPARATOR.split(strip_featuring(name), maxsplit=1)[0]
    return tuple(tokens(_BRACKET.sub(" ", main)))


def full_title(name: str) -> tuple[str, ...]:
    """A track name without decoration ("Radio Edit", "feat."), but with any version kept."""
    return tuple(tokens(strip_featuring(strip_noise(name))))


def is_same_song(group: list[Entry]) -> bool:
    """True when the group is one recording released more than once (single and album, say)."""
    return len({full_title(e.track.name) for e in group}) == 1


def _artist_keys(track: Track) -> set[str]:
    return {"".join(tokens(a)) for a in track.artists} - {""}


def _split_by_shared_artist(entries: list[Entry]) -> list[list[Entry]]:
    """Connected groups: two entries belong together when they share any artist."""
    groups: list[tuple[set[str], list[Entry]]] = []
    for entry in entries:
        keys = _artist_keys(entry.track)
        touching = [g for g in groups if g[0] & keys]
        merged_keys, merged = set(keys), [entry]
        for g in touching:
            merged_keys |= g[0]
            merged = g[1] + merged
            groups.remove(g)
        groups.append((merged_keys, merged))
    return [members for _, members in groups]


def find_groups(liked: list[Track], adding: list[Track], adding_status: str = STATUS_ADDING) -> list[list[Entry]]:
    """
    Groups of two or more different tracks that look like the same song.
    Groups that involve a song about to be added come first.
    """
    adding_uris = {t.uri for t in adding}
    entries = [Entry(t, STATUS_LIKED) for t in liked if t.uri not in adding_uris]
    entries += [Entry(t, adding_status) for t in dict.fromkeys(adding)]
    by_title: dict[tuple[str, ...], list[Entry]] = defaultdict(list)
    for entry in entries:
        key = base_title(entry.track.name)
        if key:
            by_title[key].append(entry)
    groups = [g for same in by_title.values() for g in _split_by_shared_artist(same) if len(g) > 1]
    return sorted(groups, key=lambda g: (all(e.status == STATUS_LIKED for e in g), g[0].track.label.casefold()))


def _sections(groups: list[list[Entry]]) -> str:
    sections = []
    for number, group in enumerate(groups, start=1):
        rows = [row([link(e.track.url, e.track.label), escape(e.status)]) for e in group]
        sections.append(f"<h3>{number}. {escape(group[0].track.label)}</h3>{table(['Spotify track', 'Status'], rows)}")
    return "".join(sections) or '<p class="muted">None found.</p>'


def render(groups: list[list[Entry]]) -> str:
    versions = [g for g in groups if not is_same_song(g)]
    same = [g for g in groups if is_same_song(g)]
    adding = sum(any(e.status != STATUS_LIKED for e in g) for g in groups)
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Possible duplicates</title><style>{STYLE}</style></head>
<body>
<h1>Possible duplicates in Liked Songs</h1>
<p>{len(groups)} groups of tracks that look like the same song in different versions,
{adding} of them involving a song from the YouTube playlist (listed first).
Nothing was removed or skipped.</p>
<p class="muted">To keep a song from the playlist out, add it to the corrections file with "track": null.
To remove a song already in Liked Songs, unlike it in Spotify.</p>
<h2>Different versions ({len(versions)})</h2>
<p class="muted">The same song in more than one version, such as an original and a remix.</p>
{_sections(versions)}
<h2>Same song, different release ({len(same)})</h2>
<p class="muted">One recording that Spotify lists more than once, for example as a single and on an album.</p>
{_sections(same)}
</body></html>
"""


def write(path: Path, groups: list[list[Entry]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(groups), encoding="utf-8")
    return path
