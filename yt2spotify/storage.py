"""
Files the tool keeps between runs.

- SearchCache: every Spotify search result, keyed by query. Re-runs (after an
  interruption, or a real run after a preview) reuse them instead of searching
  again, which saves time and Spotify quota.
- RunRecord: exactly what one real run added, written after every batch, so
  an undo can remove only those songs even if the run stopped partway.
"""

import json
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from yt2spotify.models import Track

CACHE_SAVE_EVERY = 25
RUN_FILE_PATTERN = "run-*.json"
TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"


def timestamp() -> str:
    return datetime.now().strftime(TIMESTAMP_FORMAT)


def _write_json(path: Path, data) -> None:
    """Write via a temporary file so an interruption never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _unused_path(directory: Path, stem: str) -> Path:
    """`stem.json`, or `stem-2.json`, `stem-3.json`, ... if runs start within the same second."""
    path = directory / f"{stem}.json"
    counter = 1
    while path.exists():
        counter += 1
        path = directory / f"{stem}-{counter}.json"
    return path


class SearchCache:
    def __init__(self, path: Path):
        self._path = path
        self._entries: dict[str, list[dict]] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        self._unsaved = 0

    def search(self, query: str, search: Callable[[str], list[Track]]) -> list[Track]:
        if query not in self._entries:
            self._entries[query] = [t.to_dict() for t in search(query)]
            self._unsaved += 1
            if self._unsaved >= CACHE_SAVE_EVERY:
                self.save()
        return [Track.from_dict(t) for t in self._entries[query]]

    def save(self) -> None:
        if self._unsaved:
            _write_json(self._path, self._entries)
            self._unsaved = 0


class RunRecord:
    """
    Stored as:
    {"youtube_playlist": url, "started": ts, "undone": bool,
     "liked": [uri, ...],
     "playlist": {"id": ..., "name": ..., "created": bool, "uris": [...]} or null}

    The file is only written once there is something to undo.
    """

    def __init__(self, path: Path, data: dict):
        self.path = path
        self.data = data

    @classmethod
    def start(cls, runs_dir: Path, youtube_playlist: str) -> "RunRecord":
        started = timestamp()
        data = {"youtube_playlist": youtube_playlist, "started": started,
                "undone": False, "liked": [], "playlist": None}
        return cls(_unused_path(runs_dir, f"run-{started}"), data)

    @classmethod
    def load(cls, path: Path) -> "RunRecord":
        return cls(path, json.loads(path.read_text(encoding="utf-8")))

    @classmethod
    def latest(cls, runs_dir: Path) -> "RunRecord | None":
        """The newest run that has not been undone yet."""
        for path in sorted(runs_dir.glob(RUN_FILE_PATTERN), reverse=True):
            record = cls.load(path)
            if not record.data["undone"]:
                return record
        return None

    def add_liked(self, uris: list[str]) -> None:
        self.data["liked"] += uris
        self._save()

    def set_playlist(self, playlist_id: str, name: str, created: bool) -> None:
        self.data["playlist"] = {"id": playlist_id, "name": name, "created": created, "uris": []}
        if created:
            self._save()

    def add_playlist_items(self, uris: list[str]) -> None:
        self.data["playlist"]["uris"] += uris
        self._save()

    def mark_undone(self) -> None:
        self.data["undone"] = True
        self._save()

    def _save(self) -> None:
        _write_json(self.path, self.data)
