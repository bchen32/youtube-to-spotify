"""
Command line:

    python -m yt2spotify sync <youtube playlist url> [--liked] [--playlist NAME] [--apply] [--review-all] [--duplicates]
    python -m yt2spotify search "<artist and title>"
    python -m yt2spotify undo [--run data/runs/run-....json]
"""

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from yt2spotify import config, duplicates, report, review
from yt2spotify.models import Status
from yt2spotify.spotify import QuotaExceeded, SpotifyApi, SpotifyError, login
from yt2spotify.storage import CorrectionsError, RunRecord, SearchCache, load_corrections, timestamp
from yt2spotify.sync import LIKED_LABEL, SyncResult, sync, undo
from yt2spotify.youtube import fetch_playlist

RESUME_HINT = (
    "Progress is saved: searches done so far are cached, and anything already added is recorded "
    "for undo. Run the same command again later to continue where it stopped."
)


def _connect() -> SpotifyApi:
    get_token = login(config.load_client_id(), config.REDIRECT_URI, config.SCOPES, config.TOKEN_PATH)
    return SpotifyApi(get_token)


def run_sync(args: argparse.Namespace) -> None:
    corrections = load_corrections(config.CORRECTIONS_PATH)
    api = _connect()
    print("Reading the YouTube playlist...")
    videos = fetch_playlist(args.url)
    print(f"Found {len(videos)} videos.")
    result = sync(
        videos, args.url, api, SearchCache(config.SEARCH_CACHE_PATH),
        liked=args.liked, playlist_name=args.playlist, apply=args.apply, runs_dir=config.RUNS_DIR,
        corrections=corrections,
    )
    path = report.write(config.REPORTS_DIR / f"report-{timestamp()}.html",
                        result.results, result.outcomes, args.apply, args.url)
    verb = "added" if args.apply else "would add"
    for outcome in result.outcomes:
        print(f"{outcome.label}: {verb} {len(outcome.to_add)}, {len(outcome.already)} already there, "
              f"{len(outcome.other_release)} already there as another release.")
    if not args.apply:
        print("Preview only. Nothing was changed. Run again with --apply to make the changes.")
    elif result.record and result.record.path.exists():
        print(f"Undo record: {result.record.path}")
    print(f"Report: {path}")
    listed = review.write(config.REVIEW_PATH, result.results, args.review_all, config.CORRECTIONS_PATH)
    print(f"Review file: {config.REVIEW_PATH} ({listed} songs)")
    webbrowser.open(path.as_uri())
    if args.duplicates:
        _check_duplicates(api, result, args.apply)


def _check_duplicates(api: SpotifyApi, result: SyncResult, applied: bool) -> None:
    """Group Liked Songs and the songs being added that look like versions of one song."""
    print("Reading Liked Songs...")
    liked = api.liked_tracks()
    to_add = next(o for o in result.outcomes if o.label == LIKED_LABEL).to_add
    tracks = {r.track.uri: r.track for r in result.results if r.status is Status.MATCHED}
    status = duplicates.STATUS_ADDED if applied else duplicates.STATUS_ADDING
    groups = duplicates.find_groups(liked, [tracks[u] for u in to_add], status)
    path = duplicates.write(config.REPORTS_DIR / f"duplicates-{timestamp()}.html", groups)
    print(f"Possible duplicates: {len(groups)} groups among {len(liked)} Liked Songs. Page: {path}")
    webbrowser.open(path.as_uri())


def run_search(args: argparse.Namespace) -> None:
    """Print Spotify results as JSON, ready to copy into the corrections file."""
    cache = SearchCache(config.SEARCH_CACHE_PATH)
    tracks = cache.search(args.query, _connect().search_tracks)
    cache.save()
    print(json.dumps([t.to_dict() for t in tracks], indent=2, ensure_ascii=False))


def run_undo(args: argparse.Namespace) -> None:
    record = RunRecord.load(Path(args.run)) if args.run else RunRecord.latest(config.RUNS_DIR)
    if record is None:
        sys.exit("No run to undo.")
    if record.data["undone"]:
        sys.exit(f"{record.path.name} was already undone.")
    playlist = record.data["playlist"]
    print(f"Undoing {record.path.name}: removing {len(record.data['liked'])} Liked Songs"
          + (f' and {len(playlist["uris"])} songs from "{playlist["name"]}"' if playlist else ""))
    undo(_connect(), record)
    print("Done.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m yt2spotify")
    commands = parser.add_subparsers(dest="command", required=True)

    sync_cmd = commands.add_parser("sync", help="Copy a YouTube playlist's songs to Spotify.")
    sync_cmd.add_argument("url", help="Public or unlisted YouTube playlist URL.")
    sync_cmd.add_argument("--liked", action="store_true", help="Add matches to Liked Songs.")
    sync_cmd.add_argument("--playlist", metavar="NAME", help="Add matches to your playlist with this name (created if missing).")
    sync_cmd.add_argument("--apply", action="store_true", help="Make the changes. Without this, only a preview is shown.")
    sync_cmd.add_argument("--review-all", action="store_true",
                          help="Also list rule matches in the review file, so they can be double-checked.")
    sync_cmd.add_argument("--duplicates", action="store_true",
                          help="With --liked: list songs that would be in Liked Songs in more than one version.")
    sync_cmd.set_defaults(handler=run_sync)

    search_cmd = commands.add_parser("search", help="Search Spotify and print the results as JSON.")
    search_cmd.add_argument("query", help='Plain words, e.g. "Under Star Miura Jam".')
    search_cmd.set_defaults(handler=run_search)

    undo_cmd = commands.add_parser("undo", help="Remove what a previous --apply run added.")
    undo_cmd.add_argument("--run", metavar="FILE", help="Run record to undo (default: the latest one).")
    undo_cmd.set_defaults(handler=run_undo)
    return parser


def main(argv: list[str] | None = None) -> None:
    # Song names use every alphabet; the Windows console default cannot print them all.
    sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "sync" and not (args.liked or args.playlist):
        parser.error("choose where to add songs: --liked, --playlist NAME, or both")
    if args.command == "sync" and args.duplicates and not args.liked:
        parser.error("--duplicates checks Liked Songs, so it needs --liked")
    try:
        args.handler(args)
    except (QuotaExceeded, KeyboardInterrupt) as error:
        sys.exit(f"Stopped. {error}\n{RESUME_HINT}")
    except (config.SettingsError, CorrectionsError, SpotifyError) as error:
        sys.exit(f"Error: {error}")
