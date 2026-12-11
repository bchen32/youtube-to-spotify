import pytest

from yt2spotify.matching import (
    REASON_ARTIST_DIFFERS, REASON_NO_CLOSE_RESULT, REASON_NO_RESULTS, REASON_TITLE_DIFFERS,
    closest, find_match, is_match,
)
from yt2spotify.models import SongGuess
from tests.fakes import track


@pytest.mark.parametrize("guess, candidate", [
    (SongGuess("Queen", "Bohemian Rhapsody"), track("Queen", "Bohemian Rhapsody - Remastered 2011")),
    (SongGuess("Daft Punk ft. Pharrell Williams", "Get Lucky"), track(("Daft Punk", "Pharrell Williams"), "Get Lucky (feat. Pharrell Williams)")),
    (SongGuess("Pharrell Williams", "Get Lucky"), track(("Daft Punk", "Pharrell Williams"), "Get Lucky")),
    (SongGuess("TaylorSwift", "Love Story"), track("Taylor Swift", "Love Story")),
    (SongGuess("The Beatles", "Let It Be"), track("Beatles", "Let It Be")),
    (SongGuess("Beyonce", "Halo"), track("Beyonc\u00e9", "Halo")),
    (SongGuess("Simon & Garfunkel", "The Boxer"), track("Simon & Garfunkel", "The Boxer")),
    (SongGuess("Queen & David Bowie", "Under Pressure"), track(("Queen", "David Bowie"), "Under Pressure")),
    (SongGuess("Kaskade with Project 46", "Chains"), track(("Kaskade", "Project 46"), "Chains")),
    (SongGuess("Kx5 (Deadmau5 & Kaskade)", "Alive"), track(("Kx5", "deadmau5"), "Alive")),
])
def test_accepts(guess, candidate):
    assert is_match(guess, candidate)


@pytest.mark.parametrize("guess, candidate", [
    (SongGuess("Queen", "Bohemian Rhapsody"), track("Queen", "Bohemian Rhapsody - Live Aid")),
    (SongGuess("Queen", "Bohemian Rhapsody"), track("Karaoke Kings", "Bohemian Rhapsody")),
    (SongGuess("Queen", "Bohemian Rhapsody"), track("Queen", "Bohemian Rhapsody (Instrumental)")),
    (SongGuess("Artist", "Song"), track("Artist", "Song - Remix")),
    (SongGuess("Artist", "Song"), track("Artist", "Song (Sped Up)")),
    (SongGuess("Taylor Swift", "Love Story"), track("Taylor Swift", "Love Story (Taylor's Version)")),
    (SongGuess("Artist", "Song"), track("Artist", "Another Song")),
    (SongGuess("Artist", "Song"), track("Artist Tribute Band", "Song")),
])
def test_rejects(guess, candidate):
    assert not is_match(guess, candidate)


def test_find_match_uses_any_reading_and_keeps_spotify_order():
    readings = [SongGuess("Get Lucky", "Daft Punk"), SongGuess("Daft Punk", "Get Lucky")]
    cover = track("Cover Band", "Get Lucky")
    real = track("Daft Punk", "Get Lucky", "real")
    duplicate = track("Daft Punk", "Get Lucky", "dupe")
    assert find_match(readings, [cover, real, duplicate]) == real
    assert find_match(readings, [cover]) is None


@pytest.mark.parametrize("results, expected_index, reason", [
    ([], None, REASON_NO_RESULTS),
    ([track("X", "Y"), track("Cover Band", "Song")], 1, REASON_ARTIST_DIFFERS),
    ([track("X", "Y"), track("Artist", "Song - Live")], 1, REASON_TITLE_DIFFERS),
    ([track("X", "Y"), track("Z", "W")], 0, REASON_NO_CLOSE_RESULT),
])
def test_closest(results, expected_index, reason):
    near, why = closest([SongGuess("Artist", "Song")], results)
    assert why == reason
    assert near == (results[expected_index] if expected_index is not None else None)
