"""Read the videos in a public or unlisted YouTube playlist (no login or key)."""

from yt_dlp import YoutubeDL

from yt2spotify.models import Video

# "in_playlist" lists the entries without opening each video, which is fast
# even for playlists of thousands of videos.
_OPTIONS = {"extract_flat": "in_playlist", "quiet": True, "skip_download": True, "ignoreerrors": True}


def _to_video(entry: dict) -> Video | None:
    if not entry or not entry.get("id"):
        return None
    channel = entry.get("channel") or entry.get("uploader")
    return Video(video_id=entry["id"], title=entry.get("title") or "", channel=channel)


def fetch_playlist(url: str) -> list[Video]:
    with YoutubeDL(_OPTIONS) as ydl:
        info = ydl.extract_info(url, download=False)
    entries = (info or {}).get("entries") or []
    return [video for video in map(_to_video, entries) if video]
