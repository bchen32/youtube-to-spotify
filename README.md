# YouTube to Spotify

Copies the songs in a public or unlisted YouTube playlist to Spotify: into
Liked Songs, into a playlist, or both.

It only adds a song when it is confident the Spotify track is the same song.
Everything else goes on a review page with clickable links, for a person to
check and add by hand. It handles playlists of thousands of songs.

- **Preview by default.** Nothing on Spotify changes unless you pass `--apply`.
- **No duplicates.** Songs already in Liked Songs or the target playlist are
  skipped, and a song that appears twice on YouTube is added once.
- **Undo.** Every real run records exactly what it added, so `undo` removes
  only those songs.
- **Picks up where it left off.** Spotify search results are saved as it
  goes, so a re-run (after an interruption, or a real run after a preview)
  does not search again. If a run stops partway, run the same command again.

---

## Setup

### 1. Python packages

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. A Spotify app (one time, about 5 minutes)

Spotify only lets scripts in through an "app" registered to your account.

1. Go to https://developer.spotify.com/dashboard and log in.
2. Click **Create app**. Fill in any name and description.
3. Under **Redirect URIs**, add exactly `http://127.0.0.1:8888/callback`.
4. Under **Which API/SDKs are you planning to use?**, tick **Web API**.
5. Save, then copy the app's **Client ID**.
6. Copy `settings.example.json` to `settings.json` and paste the Client ID in.

`settings.json` is ignored by git. No client secret is needed.

Spotify requires the account that owns the app to have **Spotify Premium**
(a Spotify rule for personal-use apps since 2026).

The first run opens your browser to approve access. After that the login is
remembered in `data/`.

---

## How to run

```powershell
# Preview: shows what would happen, changes nothing
python -m yt2spotify sync "https://www.youtube.com/playlist?list=..." --liked

# Do it
python -m yt2spotify sync "https://www.youtube.com/playlist?list=..." --liked --apply

# Into a playlist (yours with this name, or a new private one), or both
python -m yt2spotify sync "<url>" --playlist "From YouTube" --apply
python -m yt2spotify sync "<url>" --liked --playlist "From YouTube" --apply

# Undo the latest real run, or a specific one
python -m yt2spotify undo
python -m yt2spotify undo --run data/runs/run-20261207-153000.json
```

Each run writes a review page to `data/reports/` and opens it. It has:

- **Needs review**: every song that was not added, with the YouTube video,
  the closest Spotify result (if any), and why it was not accepted.
- **Matched**: every song that was matched, and whether it was added, will
  be added, or was already there.

Re-running the same command is safe: songs already added are skipped.

---

## How to run tests

```powershell
python -m pytest
```

The tests run offline. Spotify is replaced by an in-memory fake.

---

## How matching works

1. **Read the playlist.** `yt-dlp` lists each video's title and channel
   without opening every video, so thousands of songs take seconds.
2. **Read artist and title from each video.** Titles are cleaned of
   decoration like "(Official Video)", "[HD]", "(Remastered 2011)",
   "From the Motion Picture ...", and anything after " | ". Then:
   - auto-generated "Artist - Topic" channels give the artist directly;
   - "A - B" titles are tried both ways (artist first, or title first);
   - `Artist "Song"` titles are split at the quotes;
   - otherwise the channel name (minus "VEVO", "Official") is the artist.
3. **Search Spotify** once per video, with the artist and title as plain
   words. One search per video keeps large playlists within Spotify's usage
   quota.
4. **Accept only a strict match.** The Spotify track's cleaned title must
   equal the video's, and one of its artists must equal the video's artist.
   Case, accents, punctuation, "feat." credits and remaster labels are
   ignored. Words that mean a different recording (live, remix, acoustic,
   instrumental, sped up, "Taylor's Version", ...) are not ignored, so they
   must appear on both sides.

Rule 4 is strict on purpose: a wrong song added silently is worse than a
right song left on the review page. Expect some real matches on the review
page, usually because of unusual titles. Each comes with the reason and the
closest Spotify result, so most are a quick check.

---

## Limits

- **Songs not on Spotify cannot be added.** They appear on the review page.
- **Spotify limits how fast and how much an app can call it.** Short "slow
  down" replies are waited out automatically. If Spotify reports the app's
  longer-term quota is used up, the run stops with a message. Re-run later;
  saved search results mean no work is repeated.
- **Undo** removes what a run added. If the run created the playlist, undo
  removes the whole playlist from your library (Spotify has no "delete";
  this is the same as deleting it in the app).
- **Public and unlisted playlists only.** Private playlists would need a
  Google login.

---

## Code layout

```
yt2spotify/
  cli.py        command line: sync, undo
  sync.py       main flow: match all videos, add to each target, undo
  youtube.py    read a YouTube playlist (yt-dlp)
  titles.py     video -> possible (artist, title) readings and search queries
  text.py       title cleanup shared by both sides
  matching.py   the strict match rule, and "closest result" for review
  spotify.py    Spotify Web API calls, batching, rate-limit waits, login
  storage.py    search cache and undo records (in data/)
  report.py     the HTML review page
  config.py     file locations and Spotify login settings
  models.py     plain data types
```

`matching.py`, `titles.py` and `text.py` have no network or file access,
so the matching rules can be changed and tested on their own. The search
cache stores raw Spotify results rather than match decisions, so a changed
rule takes effect on the next run without searching again.

The Spotify client calls the Web API directly because Spotify moved personal
apps to new endpoints in 2026 (`/me/library` for Liked Songs,
`/me/playlists` to create playlists, `/playlists/{id}/items` for contents).
`spotipy` is used only for the browser login.
