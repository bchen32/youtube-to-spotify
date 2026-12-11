import pytest

from yt2spotify.models import SongGuess, Video
from yt2spotify.text import strip_noise, title_key
from yt2spotify.titles import channel_artist, guesses, is_unavailable, search_query


def video(title: str, channel: str | None = "Some Channel") -> Video:
    return Video(video_id="abc", title=title, channel=channel)


@pytest.mark.parametrize("raw, expected", [
    ("Queen - Bohemian Rhapsody (Official Video Remastered)", "Queen - Bohemian Rhapsody"),
    ("Song [HD] (Lyrics)", "Song"),
    ("Song - Remastered 2011", "Song"),
    ("Song - 2011 Remaster", "Song"),
    ("Song (Live at Wembley)", "Song (Live at Wembley)"),
    ("Song (Acoustic Version)", "Song (Acoustic Version)"),
    ("Song (Taylor's Version)", "Song (Taylor's Version)"),
    ("Artist - Song - Official Music Video", "Artist - Song"),
    ("Song (2009)", "Song (2009)"),
    ("Angie - OFFICIAL PROMO (Version 1)", "Angie"),
    ("Lights (Official HD Video - 1978)", "Lights"),
    ("Every Color (Lyrics/Lyric Video)", "Every Color"),
    ("Byte [Premiere]", "Byte"),
    ("Do You Mind [Animation]", "Do You Mind"),
    ("Song [M/V]", "Song"),
    ('Zero - From the Original Motion Picture "Ralph Breaks The Internet"', "Zero"),
    ("Song (From \u201cSome Show\u201d)", "Song"),
    ("The Beatles - From Me to You", "The Beatles - From Me to You"),
    ("Song (Club Mix)", "Song (Club Mix)"),
])
def test_strip_noise(raw, expected):
    assert strip_noise(raw) == expected


@pytest.mark.parametrize("a, b", [
    ("Don't Stop Me Now", "Dont Stop Me Now"),
    ("Caf\u00e9 del Mar", "Cafe Del Mar"),
    ("Song (feat. Someone)", "Song"),
    ("Song ft. Someone", "Song"),
    ("Song (with Someone)", "Song"),
    ("Rock & Roll", "Rock and Roll"),
])
def test_title_key_equal(a, b):
    assert title_key(a) == title_key(b)


@pytest.mark.parametrize("a, b", [
    ("Song", "Song (Live)"),
    ("Song", "Song - Remix"),
    ("Song", "Song (Taylor's Version)"),
    ("Song", "Song (Sped Up)"),
])
def test_title_key_different(a, b):
    assert title_key(a) != title_key(b)


def test_topic_channel_reading_comes_first():
    found = guesses(video("Bohemian Rhapsody (Remastered 2011)", "Queen - Topic"))
    assert found[0] == SongGuess("Queen", "Bohemian Rhapsody")


def test_dash_title_gives_both_orientations():
    found = guesses(video("Daft Punk - Get Lucky (Official Audio)"))
    assert found == [SongGuess("Daft Punk", "Get Lucky"), SongGuess("Get Lucky", "Daft Punk")]


def test_en_dash_separator():
    assert guesses(video("Artist \u2013 Song"))[0] == SongGuess("Artist", "Song")


def test_quoted_song_title():
    assert guesses(video('Artist "Song" (Official Video)')) == [SongGuess("Artist", "Song")]


def test_plain_title_uses_channel_as_artist():
    assert guesses(video("Song (Official Video)", "ArtistVEVO")) == [SongGuess("Artist", "Song")]


def test_no_channel_and_no_separator_gives_nothing():
    assert guesses(video("Just A Title", None)) == []


@pytest.mark.parametrize("channel, expected", [
    ("Queen - Topic", "Queen"), ("TaylorSwiftVEVO", "TaylorSwift"), ("Queen Official", "Queen"), (None, ""),
])
def test_channel_artist(channel, expected):
    assert channel_artist(channel) == expected


def test_unavailable():
    assert is_unavailable(video("[Deleted video]"))
    assert is_unavailable(video("", None))
    assert not is_unavailable(video("Song"))


def test_search_query():
    assert search_query([SongGuess("Daft Punk ft. Pharrell", 'Get "Lucky"')]) == "Daft Punk Get Lucky"
    assert search_query([]) is None


def test_context_after_pipe_is_ignored():
    found = guesses(video("RISE (ft. The Glitch Mob) | Worlds 2018 - League of Legends", "League of Legends"))
    assert found == [SongGuess("League of Legends", "RISE (ft. The Glitch Mob)")]
    found = guesses(video("Mat Zo & Porter Robinson - Easy (Official Music Video) | Ministry of Sound"))
    assert found[0] == SongGuess("Mat Zo & Porter Robinson", "Easy")
