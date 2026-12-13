from yt2spotify.duplicates import STATUS_ADDING, STATUS_LIKED, base_title, find_groups, is_same_song
from tests.fakes import track


def test_base_title_drops_versions_and_credits():
    assert base_title("Floating (feat. Khalid) - Ekali Remix") == base_title("Floating")
    assert base_title("Mr. Brightside - Live") == ("mr", "brightside")
    assert base_title("Turn It Down (with Rebecca & Fiona) - Kaskade's ICE Mix") == ("turn", "it", "down")


def test_groups_versions_of_the_same_song():
    original = track("Alina Baraz", "Floating", "orig")
    remix = track(("Alina Baraz", "Ekali"), "Floating (feat. Khalid) - Ekali Remix", "remix")
    other = track("Someone Else", "Floating", "other")
    unrelated = track("Alina Baraz", "Electric", "elec")
    [group] = find_groups([original, other, unrelated], [remix])
    assert {(e.track.uri, e.status) for e in group} == {(original.uri, STATUS_LIKED), (remix.uri, STATUS_ADDING)}


def test_groups_involving_new_songs_come_first_and_singletons_are_dropped():
    a1, a2 = track("A", "Song", "a1"), track("A", "Song - Live", "a2")
    b1, b2 = track("B", "Tune", "b1"), track("B", "Tune (Remix)", "b2")
    lonely = track("C", "Alone", "c")
    groups = find_groups([b1, b2, a1, lonely], [a2])
    assert [sorted(e.track.uri for e in g) for g in groups] == [
        sorted([a1.uri, a2.uri]), sorted([b1.uri, b2.uri]),
    ]


def test_song_being_added_is_not_also_listed_as_liked():
    song = track("A", "Song", "s")
    assert find_groups([song], [song]) == []


def test_same_song_versus_different_versions():
    single, album = track("A", "Song", "single"), track("A", "Song - Radio Edit", "album")
    remix = track("A", "Song - B Remix", "remix")
    [same] = find_groups([single], [album])
    [mixed] = find_groups([single], [remix])
    assert is_same_song(same) and not is_same_song(mixed)
