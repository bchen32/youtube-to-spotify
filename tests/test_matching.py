"""
Matching cases. Most come from real playlist titles, so a rule change that
breaks a real-world match or lets a known wrong match through fails here.
"""

import pytest

from yt2spotify.matching import (
    REASON_ARTIST_DIFFERS, REASON_EXTRA_WORDS, REASON_NO_CLOSE_RESULT, REASON_NO_RESULTS,
    REASON_TITLE_DIFFERS, REASON_VERSION_DIFFERS, VideoText, check, closest, find_match,
)
from yt2spotify.models import Video
from tests.fakes import track


def video(title: str, channel: str | None = "Some Channel") -> Video:
    return Video(video_id="abc", title=title, channel=channel)


@pytest.mark.parametrize("title, channel, candidate", [
    ("Queen - Bohemian Rhapsody (Official Video Remastered)", "Queen Official", track("Queen", "Bohemian Rhapsody - Remastered 2011")),
    ("Daft Punk ft. Pharrell Williams - Get Lucky", None, track(("Daft Punk", "Pharrell Williams"), "Get Lucky (feat. Pharrell Williams)")),
    ("Love Story", "TaylorSwiftVEVO", track("Taylor Swift", "Love Story")),
    ("The Beatles - Let It Be", None, track("Beatles", "Let It Be")),
    ("Beyonce - Halo", None, track("Beyonc\u00e9", "Halo")),
    ("Bohemian Rhapsody", "Queen - Topic", track("Queen", "Bohemian Rhapsody")),
    ("Tokyo Machine - SPOOKY [Monstercat Release]", "Monstercat Uncaged", track("Tokyo Machine", "SPOOKY")),
    ("Boy In Space -Dance Alone (Official Lyric Video)", "Boy In Space", track("Boy In Space", "Dance Alone")),
    ("ILLENIUM and Natalie Taylor- Fragments (Official Audio)", "ILLENIUM", track(("ILLENIUM", "Natalie Taylor"), "Fragments")),
    ("RISE (ft. The Glitch Mob) | Worlds 2018 - League of Legends", "League of Legends", track(("League of Legends", "The Glitch Mob"), "RISE")),
    ("Heavy Is The Crown ft. Linkin Park (Official Music Video) | League of Legends", "League of Legends", track("Linkin Park", "Heavy Is the Crown")),
    ("Die For You ft. Grabbitz // Official Music Video // VALORANT Champions 2021", "VALORANT", track(("VALORANT", "Grabbitz"), "Die For You")),
    ("Kendrick Lamar - HUMBLE. (Skrillex Remix) [Official Audio]", None, track(("Skrillex", "Kendrick Lamar"), "HUMBLE. - SKRILLEX REMIX")),
    ("Alina Baraz - Floating ft. Khalid (Ekali Remix)", None, track(("Alina Baraz", "Ekali", "Khalid"), "Floating (feat. Khalid) - Ekali Remix")),
    ("Zenzenzense - movie ver.", "RADWIMPS", track("RADWIMPS", "Zenzenzense - movie ver.")),
    ("Audien - Something Better ft. Lady Antebellum", None, track(("Audien", "Lady A"), "Something Better")),
    ("Jungkook - Still With You (Audio)", None, track("Jung Kook", "Still With You")),
    ("Kaskade with Project 46 - Chains [Lyrics/Lyric Video]", None, track(("Kaskade", "Project 46"), "Chains")),
    ("alt-J (\u2206) Fitzpleasure", "alt-J", track("alt-J", "Fitzpleasure")),
    ("Flux Pavilion - Endless Fantasy feat. Eli-Rose Sanford", None, track(("Flux Pavilion", "Eli-Rose Sanford"), "Endless Fantasy")),
])
def test_accepts(title, channel, candidate):
    assert check(VideoText.of(video(title, channel)), candidate) is None


@pytest.mark.parametrize("title, channel, candidate, reason", [
    # Remixes and other versions never match the original, or another remix.
    ("Alina Baraz - Floating ft. Khalid (Ekali Remix)", None, track(("Alina Baraz", "Khalid"), "Floating"), REASON_VERSION_DIFFERS),
    ("Owl City - Fireflies (Said The Sky Remix)", None, track("Owl City", "Fireflies - Adam Young Remix"), REASON_TITLE_DIFFERS),
    ("Queen - Bohemian Rhapsody", None, track("Queen", "Bohemian Rhapsody - Live Aid"), REASON_TITLE_DIFFERS),
    ("Queen - Bohemian Rhapsody", None, track("Queen", "Bohemian Rhapsody (Instrumental)"), REASON_TITLE_DIFFERS),
    ("Artist - Song (Sped Up)", None, track("Artist", "Song"), REASON_VERSION_DIFFERS),
    ("Taylor Swift - Love Story", None, track("Taylor Swift", "Love Story (Taylor's Version)"), REASON_TITLE_DIFFERS),
    ("Taylor Swift - Love Story (Taylor's Version)", None, track("Taylor Swift", "Love Story"), REASON_VERSION_DIFFERS),
    ("Light Switch - Charlie Puth (xooos cover)", "xooos", track("Charlie Puth", "Light Switch"), REASON_VERSION_DIFFERS),
    # Covers, tributes and karaoke credits.
    ("Queen - Bohemian Rhapsody", None, track("Karaoke Kings", "Bohemian Rhapsody"), REASON_ARTIST_DIFFERS),
    ("Kinsey - Simple [Music Video]", "Proximity", track("Alex Kinsey", "Simple"), REASON_ARTIST_DIFFERS),
    # A different song by the same artist, or one with extra words outside brackets.
    ("Artist - Song", None, track("Artist", "Another Song"), REASON_TITLE_DIFFERS),
    ("Artist - Go Go Go", None, track("Artist", "Go"), REASON_EXTRA_WORDS),
    ("Shawn Mendes, Zedd - Lost In Japan [Lyrics]", None, track("Shawn Mendes", "Lost In Japan"), REASON_EXTRA_WORDS),
    ("Artist - Song", None, track("Someone", "Elsewhere"), REASON_NO_CLOSE_RESULT),
])
def test_rejects(title, channel, candidate, reason):
    assert check(VideoText.of(video(title, channel)), candidate) == reason


def test_find_match_keeps_spotify_order():
    v = video("Daft Punk - Get Lucky")
    cover = track("Cover Band", "Get Lucky")
    real = track("Daft Punk", "Get Lucky", "real")
    duplicate = track("Daft Punk", "Get Lucky", "dupe")
    assert find_match(v, [cover, real, duplicate]) == real
    assert find_match(v, [cover]) is None


@pytest.mark.parametrize("title, results, expected_index, reason", [
    ("Artist - Song", [], None, REASON_NO_RESULTS),
    ("Artist - Song", [track("X", "Y"), track("Cover Band", "Song")], 1, REASON_ARTIST_DIFFERS),
    ("Artist - Song (Live)", [track("Artist", "Other"), track("Artist", "Song")], 1, REASON_VERSION_DIFFERS),
    ("Artist - Song", [track("X", "Y"), track("Artist", "Other")], 1, REASON_TITLE_DIFFERS),
    ("Artist - Song", [track("X", "Y"), track("Z", "W")], 0, REASON_NO_CLOSE_RESULT),
])
def test_closest(title, results, expected_index, reason):
    near, why = closest(video(title), results)
    assert why == reason
    assert near == (results[expected_index] if expected_index is not None else None)
