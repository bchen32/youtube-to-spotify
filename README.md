# YouTube to Spotify

Copies the songs in a public or unlisted YouTube playlist to Spotify: into
Liked Songs, into a playlist, or both.

It only adds a song when it is confident the Spotify track is the same song.
Everything else goes on a review page with clickable links, for a person to
check and add by hand. It handles playlists of thousands of songs.

- **Preview by default.** Nothing on Spotify changes unless you pass `--apply`.
- **No duplicates.** Songs already in Liked Songs or the target playlist are
  skipped, including the same recording saved under another Spotify release
  (for example the single when the album copy is already liked). A song that
  appears twice on YouTube is added once.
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

# Also list the rules' matches in the review file, to double-check them
python -m yt2spotify sync "<url>" --liked --review-all

# Also list songs that would be in Liked Songs in more than one version
python -m yt2spotify sync "<url>" --liked --duplicates

# Search Spotify by hand (prints results ready to copy into corrections)
python -m yt2spotify search "Under Star Miura Jam"

# Undo the latest real run, or a specific one
python -m yt2spotify undo
python -m yt2spotify undo --run data/runs/run-20261207-153000.json
```

Each run writes a review page to `data/reports/` and opens it. It has:

- **Needs review**: every song that was not added, with the YouTube video,
  the closest Spotify result (if any), and why it was not accepted.
- **Corrections**: every song decided by the corrections file (a chosen
  track or a skip), with its reason.
- **Matched**: every song the rules matched that was added (or, in a
  preview, will be added) to at least one target.
- **Already there**: rule matches that every target already had.

Each run also writes `data/review.json` for a Claude session to work
through (see below).

With `--duplicates`, the run also reads all of Liked Songs and writes a
`data/reports/duplicates-....html` page of tracks that look like the same
song more than once, across what is already liked and what will be added:

- **Different versions**: for example an original and a remix, or a studio
  and a live version.
- **Same song, different release**: one recording that Spotify lists more
  than once, such as a single and the album copy.

Tracks are grouped when their titles match once version and credit text is
removed and they share an artist. Nothing is removed or skipped; the page is
for deciding what to keep.

Re-running the same command is safe: songs already added are skipped.

---

## Reviewing with Claude

The rules only accept a song when they are sure. The rest can be decided by
a person, or by asking a normal Claude session (for example in Claude Code,
opened in this folder) to review them. Its decisions go in
`data/corrections.json`, which overrides the rules on every later run.

1. Run a preview. Add `--review-all` to also have the rules' matches
   double-checked.
2. Ask a Claude session: *"Review data/review.json and write
   data/corrections.json, following the README section 'Reviewing with
   Claude'."*
3. Run the preview again and check the **Corrections** section of the report.
4. Run with `--apply`.

**`data/review.json`** lists the songs to decide. Each entry has the YouTube
`video_id`, `youtube_title`, `channel` and `youtube_url`, and either:

- `"status": "needs review"`, with `why_not_matched` and `spotify_results`
  (every result from the saved search, up to 10), or
- `"status": "matched by rules"`, with `rules_pick` (only with `--review-all`).

Songs that already have a correction, and deleted or private videos, are
not listed.

**`data/corrections.json`** is keyed by YouTube video id:

```json
{
  "dQw4w9WgXcQ": {
    "youtube_title": "Artist - Song (Official Video)",
    "track": {"uri": "spotify:track:...", "name": "Song", "artists": ["Artist"]},
    "reason": "same song; the title had extra words"
  },
  "abc123def45": {
    "youtube_title": "Artist - Song (Some DJ Mashup)",
    "track": null,
    "reason": "mashup, not on Spotify"
  }
}
```

- `track` is one track copied exactly from `spotify_results`, `rules_pick`, or
  the output of the `search` command, or `null` to leave the song out.
- `youtube_title` is only there to make the file readable.
- A correct rule match needs no entry.

Guidance for the reviewer:

- **Only pick a track that is the same recording.** A remix, live version,
  cover, sped-up or slowed version, mashup or "Taylor's Version" counts as a
  different song unless the YouTube title says that version too.
- **Credits can differ in form.** "ELO" and "Electric Light Orchestra" are the
  same artist, and so are a channel name and the artist it uploads for.
- **When unsure, leave the song out of the file.** It stays on the review page
  for a person instead of being guessed. Use `null` only when the song is
  clearly not on Spotify or not wanted.
- **When no result fits** but the song may be on Spotify, run
  `python -m yt2spotify search "<artist> <title>"` with a better search. Each
  search uses one of the app's limited Spotify requests.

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
2. **Search Spotify** once per video, with a likely artist and title as plain
   words. One search per video keeps large playlists within Spotify's usage
   quota. Every result is saved.
3. **Check each result against the whole YouTube title.** The title is first
   cleaned of decoration like "(Official Video)", "[HD]", "(Remastered 2011)"
   and "From the Motion Picture ...", and case, accents and punctuation are
   ignored. A result is accepted only when:
   - its song title appears in the YouTube title, as whole words in order;
   - one of its artists appears in the YouTube title or its "ft." credits,
     or is the channel name;
   - words that mean a different recording (remix, live, acoustic, cover,
     VIP, mashup, sped up, "Taylor's Version", ...) appear on both sides or
     on neither;
   - every word outside brackets in the YouTube title is part of the title,
     an artist, a joining word ("x", "and", "ft.") or decoration. Extra words
     inside brackets, like "[Monstercat Release]", and text after " | " or
     " // " are allowed.
4. **A correction, if there is one, overrides all of this** and the song is
   not searched at all.

The rules are strict on purpose: a wrong song added silently is worse than a
right song left for review. The review step covers the rest.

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
  cli.py        command line: sync, search, undo
  sync.py       main flow: corrections, then rules, then add to each target; undo
  youtube.py    read a YouTube playlist (yt-dlp)
  titles.py     video -> Spotify search query
  text.py       title cleanup shared by both sides
  matching.py   the strict match rule, and "closest result" for review
  spotify.py    Spotify Web API calls, batching, rate-limit waits, login
  storage.py    search cache, undo records and corrections (in data/)
  report.py     the HTML report page
  review.py     the review file for a Claude session
  duplicates.py groups of near-duplicate songs across Liked Songs
  releases.py   when two Spotify tracks are the same song (other release)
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
