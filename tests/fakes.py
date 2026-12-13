"""An in-memory stand-in for SpotifyApi, so the full flow can be tested offline."""

from yt2spotify.models import Track


def track(artists: str | tuple[str, ...], name: str, track_id: str | None = None) -> Track:
    artists = (artists,) if isinstance(artists, str) else artists
    track_id = track_id or f"{artists[0]}-{name}".replace(" ", "_")
    return Track(uri=f"spotify:track:{track_id}", name=name, artists=artists)


class FakeSpotify:
    def __init__(self, catalog: dict[str, list[Track]] | None = None):
        self.catalog = catalog or {}          # query -> results
        self.searches: list[str] = []
        self.liked: list[str] = []
        self.playlists: dict[str, dict] = {}  # id -> {"name", "uris"}
        self.unfollowed: list[str] = []
        self.tracks_by_uri = {t.uri: t for results in self.catalog.values() for t in results}

    def _track(self, uri: str) -> Track:
        """The catalog track for a URI, or a placeholder for one the test added by URI alone."""
        return self.tracks_by_uri.get(uri) or track("Unknown", uri, uri.removeprefix("spotify:track:"))

    def search_tracks(self, query: str) -> list[Track]:
        self.searches.append(query)
        return self.catalog.get(query, [])

    def liked_tracks(self):
        return [self._track(u) for u in self.liked]

    def save_to_library(self, uris):
        self.liked += [u for u in uris if u not in self.liked]

    def remove_from_library(self, uris):
        uris = list(uris)
        self.liked = [u for u in self.liked if u not in uris]
        self.unfollowed += [u.removeprefix("spotify:playlist:") for u in uris if u.startswith("spotify:playlist:")]

    def find_own_playlist(self, name):
        return next((pid for pid, p in self.playlists.items() if p["name"] == name), None)

    def create_playlist(self, name, description):
        playlist_id = f"pl{len(self.playlists) + 1}"
        self.playlists[playlist_id] = {"name": name, "uris": []}
        return playlist_id

    def playlist_tracks(self, playlist_id):
        return [self._track(u) for u in self.playlists[playlist_id]["uris"]]

    def add_to_playlist(self, playlist_id, uris):
        self.playlists[playlist_id]["uris"] += list(uris)

    def remove_from_playlist(self, playlist_id, uris):
        uris = list(uris)
        playlist = self.playlists[playlist_id]
        playlist["uris"] = [u for u in playlist["uris"] if u not in uris]

    def unfollow_playlist(self, playlist_id):
        self.remove_from_library([f"spotify:playlist:{playlist_id}"])
