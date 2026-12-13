import pytest

from yt2spotify.spotify import QuotaExceeded, SpotifyApi, SpotifyError


class FakeResponse:
    def __init__(self, status: int, body=None, headers=None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.ok = status < 400
        self.content = b"x" if body is not None else b""
        self.text = str(body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


SEARCH_BODY = {"tracks": {"items": [
    {"uri": "spotify:track:1", "name": "Song", "artists": [{"name": "A"}, {"name": "B"}]},
    None,
]}}


def make(responses):
    session = FakeSession(responses)
    waits = []
    return SpotifyApi(lambda: "token", session=session, sleep=waits.append), session, waits


def test_search_parses_tracks():
    api, session, _ = make([FakeResponse(200, SEARCH_BODY)])
    [found] = api.search_tracks("q")
    assert found.artists == ("A", "B") and found.uri == "spotify:track:1"
    assert session.calls[0][2]["headers"]["Authorization"] == "Bearer token"


def test_waits_for_retry_after_then_retries():
    api, _, waits = make([FakeResponse(429, {}, {"Retry-After": "7"}), FakeResponse(200, SEARCH_BODY)])
    api.search_tracks("q")
    assert waits == [7]


def test_quota_exceeded_stops():
    body = {"error": {"status": 429, "reason": "QUOTA_EXCEEDED"}}
    api, _, _ = make([FakeResponse(429, body)])
    with pytest.raises(QuotaExceeded):
        api.search_tracks("q")


def test_client_error_raises():
    api, _, _ = make([FakeResponse(403, {"error": "nope"})])
    with pytest.raises(SpotifyError):
        api.search_tracks("q")


def test_library_calls_are_batched_by_40():
    uris = [f"spotify:track:{i}" for i in range(85)]
    api, session, _ = make([FakeResponse(200)] * 3)
    api.save_to_library(uris)
    sizes = [len(call[2]["params"]["uris"].split(",")) for call in session.calls]
    assert sizes == [40, 40, 5]
    assert all(call[0] == "PUT" and call[1].endswith("/me/library") for call in session.calls)


def test_playlist_items_follow_pages_and_read_item_field():
    page1 = {"items": [{"item": {"uri": "spotify:track:1", "name": "a", "artists": []}}], "next": "https://next"}
    page2 = {"items": [{"track": {"uri": "spotify:track:2", "name": "b", "artists": []}}, {"item": None}], "next": None}
    api, session, _ = make([FakeResponse(200, page1), FakeResponse(200, page2)])
    assert [t.uri for t in api.playlist_tracks("p")] == ["spotify:track:1", "spotify:track:2"]
    assert session.calls[1][1] == "https://next"


def test_find_own_playlist_ignores_other_owners():
    me = FakeResponse(200, {"id": "me"})
    page = {"items": [
        {"id": "theirs", "name": "Mix", "owner": {"id": "other"}},
        {"id": "mine", "name": "Mix", "owner": {"id": "me"}},
    ], "next": None}
    api, _, _ = make([me, FakeResponse(200, page)])
    assert api.find_own_playlist("Mix") == "mine"
