"""
File locations and Spotify login settings.

Everything the tool writes lives under DATA_DIR, which git ignores. The only
setting a person supplies is their Spotify app's client ID, in SETTINGS_PATH.
"""

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = REPO_ROOT / "settings.json"
SETTINGS_EXAMPLE_PATH = REPO_ROOT / "settings.example.json"
CLIENT_ID_KEY = "spotify_client_id"

DATA_DIR = REPO_ROOT / "data"
TOKEN_PATH = DATA_DIR / "spotify_token.json"
SEARCH_CACHE_PATH = DATA_DIR / "search_cache.json"
RUNS_DIR = DATA_DIR / "runs"
REPORTS_DIR = DATA_DIR / "reports"
REVIEW_PATH = DATA_DIR / "review.json"
CORRECTIONS_PATH = DATA_DIR / "corrections.json"

# Spotify rejects "localhost" redirects; a loopback IP is required. The same
# value must be registered in the Spotify app's settings.
REDIRECT_URI = "http://127.0.0.1:8888/callback"

SCOPES = " ".join([
    "user-library-read",
    "user-library-modify",
    "user-follow-read",
    "user-follow-modify",
    "playlist-read-private",
    "playlist-modify-private",
    "playlist-modify-public",
])


class SettingsError(RuntimeError):
    pass


def load_client_id() -> str:
    if not SETTINGS_PATH.exists():
        raise SettingsError(
            f"Missing {SETTINGS_PATH.name}. Copy {SETTINGS_EXAMPLE_PATH.name} to "
            f"{SETTINGS_PATH.name} and fill in your Spotify app's client ID (see README)."
        )
    client_id = json.loads(SETTINGS_PATH.read_text(encoding="utf-8")).get(CLIENT_ID_KEY, "")
    if not client_id.strip():
        raise SettingsError(f'"{CLIENT_ID_KEY}" is empty in {SETTINGS_PATH.name}.')
    return client_id.strip()
