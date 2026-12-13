"""
A small client for the Spotify Web API endpoints this tool uses.

It calls the endpoints directly (rather than through spotipy's wrappers)
because Spotify moved Development Mode apps to new paths in 2026:
/me/library for Liked Songs, /me/playlists for creating playlists, and
/playlists/{id}/items for playlist contents. spotipy is used only for login.
"""

import time
from collections.abc import Callable, Iterable, Iterator
from itertools import batched

import requests

from yt2spotify.models import Track

API_BASE = "https://api.spotify.com/v1"
REQUEST_TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 6
DEFAULT_RETRY_AFTER_SECONDS = 5
SERVER_ERROR_BACKOFF_SECONDS = 5
LONG_WAIT_NOTICE_SECONDS = 30

# Per-request limits set by Spotify for Development Mode apps.
SEARCH_LIMIT = 10
LIBRARY_BATCH = 40
PLAYLIST_BATCH = 100
PAGE_SIZE = 50

HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVER_ERROR = 500
QUOTA_EXCEEDED_REASON = "QUOTA_EXCEEDED"
PLAYLIST_URI_PREFIX = "spotify:playlist:"


class QuotaExceeded(RuntimeError):
    """Spotify's longer-term usage quota for the app is used up; waiting briefly will not help."""


class SpotifyError(RuntimeError):
    pass


def _parse_track(item: dict | None) -> Track | None:
    if not item or not item.get("uri"):
        return None
    artists = tuple(a["name"] for a in item.get("artists") or [] if a.get("name"))
    return Track(uri=item["uri"], name=item.get("name") or "", artists=artists)


class SpotifyApi:
    def __init__(
        self,
        get_token: Callable[[], str],
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._get_token = get_token
        self._session = session or requests.Session()
        self._sleep = sleep

    # ----- transport -----

    def _request(self, method: str, path_or_url: str, *, params=None, body=None):
        url = path_or_url if path_or_url.startswith("http") else API_BASE + path_or_url
        for _ in range(MAX_ATTEMPTS):
            response = self._session.request(
                method, url, params=params, json=body, timeout=REQUEST_TIMEOUT_SECONDS,
                headers={"Authorization": f"Bearer {self._get_token()}"},
            )
            if response.status_code == HTTP_TOO_MANY_REQUESTS:
                self._wait_for_rate_limit(response)
                continue
            if response.status_code >= HTTP_SERVER_ERROR:
                self._sleep(SERVER_ERROR_BACKOFF_SECONDS)
                continue
            if not response.ok:
                raise SpotifyError(f"{method} {url} failed ({response.status_code}): {response.text}")
            return response.json() if response.content else None
        raise SpotifyError(f"{method} {url} kept failing after {MAX_ATTEMPTS} attempts")

    def _wait_for_rate_limit(self, response: requests.Response) -> None:
        try:
            reason = response.json().get("error", {}).get("reason")
        except ValueError:
            reason = None
        if reason == QUOTA_EXCEEDED_REASON:
            raise QuotaExceeded("Spotify says this app's usage quota is used up. Try again later.")
        seconds = int(response.headers.get("Retry-After", DEFAULT_RETRY_AFTER_SECONDS))
        if seconds >= LONG_WAIT_NOTICE_SECONDS:
            print(f"Spotify asked to slow down; waiting {seconds} seconds...")
        self._sleep(seconds)

    def _pages(self, path: str, params: dict) -> Iterator[dict]:
        page = self._request("GET", path, params={**params, "limit": PAGE_SIZE})
        while page:
            yield from page.get("items") or []
            page = self._request("GET", page["next"]) if page.get("next") else None

    # ----- search -----

    def search_tracks(self, query: str) -> list[Track]:
        data = self._request("GET", "/search", params={"q": query, "type": "track", "limit": SEARCH_LIMIT})
        items = (data or {}).get("tracks", {}).get("items") or []
        return [t for t in map(_parse_track, items) if t]

    # ----- Liked Songs (and following playlists) via /me/library -----

    def library_contains(self, uris: list[str]) -> list[bool]:
        found: list[bool] = []
        for chunk in batched(uris, LIBRARY_BATCH):
            found += self._request("GET", "/me/library/contains", params={"uris": ",".join(chunk)})
        return found

    def liked_tracks(self) -> list[Track]:
        """Everything in Liked Songs. Listing still uses /me/tracks; only saving moved to /me/library."""
        entries = self._pages("/me/tracks", {})
        return [t for t in (_parse_track(e.get("track") or e.get("item")) for e in entries if e) if t]

    def save_to_library(self, uris: Iterable[str]) -> None:
        self._library_call("PUT", uris)

    def remove_from_library(self, uris: Iterable[str]) -> None:
        self._library_call("DELETE", uris)

    def _library_call(self, method: str, uris: Iterable[str]) -> None:
        for chunk in batched(uris, LIBRARY_BATCH):
            self._request(method, "/me/library", params={"uris": ",".join(chunk)})

    # ----- playlists -----

    def current_user_id(self) -> str:
        return self._request("GET", "/me")["id"]

    def find_own_playlist(self, name: str) -> str | None:
        """ID of the first playlist with this exact name that the current user owns."""
        me = self.current_user_id()
        mine = (p for p in self._pages("/me/playlists", {}) if p and p.get("owner", {}).get("id") == me)
        return next((p["id"] for p in mine if p.get("name") == name), None)

    def create_playlist(self, name: str, description: str) -> str:
        body = {"name": name, "public": False, "description": description}
        return self._request("POST", "/me/playlists", body=body)["id"]

    def playlist_item_uris(self, playlist_id: str) -> set[str]:
        entries = self._pages(f"/playlists/{playlist_id}/items", {})
        items = (e.get("item") or e.get("track") for e in entries if e)
        return {t.uri for t in map(_parse_track, items) if t}

    def add_to_playlist(self, playlist_id: str, uris: Iterable[str]) -> None:
        for chunk in batched(uris, PLAYLIST_BATCH):
            self._request("POST", f"/playlists/{playlist_id}/items", body={"uris": list(chunk)})

    def remove_from_playlist(self, playlist_id: str, uris: Iterable[str]) -> None:
        for chunk in batched(uris, PLAYLIST_BATCH):
            body = {"items": [{"uri": uri} for uri in chunk]}
            self._request("DELETE", f"/playlists/{playlist_id}/items", body=body)

    def unfollow_playlist(self, playlist_id: str) -> None:
        """Spotify has no delete; unfollowing your own playlist removes it from your library."""
        self.remove_from_library([PLAYLIST_URI_PREFIX + playlist_id])


def login(client_id: str, redirect_uri: str, scopes: str, token_path) -> Callable[[], str]:
    """
    Log in once in the browser (PKCE, so no client secret is needed) and
    return a function that gives a fresh access token, refreshing as needed.
    """
    from spotipy.cache_handler import CacheFileHandler
    from spotipy.oauth2 import SpotifyPKCE

    token_path.parent.mkdir(parents=True, exist_ok=True)
    auth = SpotifyPKCE(
        client_id=client_id, redirect_uri=redirect_uri, scope=scopes,
        cache_handler=CacheFileHandler(cache_path=str(token_path)), open_browser=True,
    )
    auth.get_access_token()
    return auth.get_access_token
