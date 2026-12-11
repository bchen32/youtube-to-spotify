"""
A self-contained HTML page with clickable links:

- "Needs review": every video that was not matched, with the closest Spotify
  result (if any) and why it was not accepted, for a person to check by hand.
- "Matched": every accepted match and what happened to it in each target,
  for spot-checking.
"""

from html import escape
from pathlib import Path

from yt2spotify.models import MatchResult, Status
from yt2spotify.sync import TargetOutcome

_STYLE = """
body { font-family: system-ui, sans-serif; margin: 2rem; color: #222; }
table { border-collapse: collapse; width: 100%; margin-bottom: 2rem; }
th, td { text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid #ddd; vertical-align: top; }
th { background: #f4f4f4; }
.muted { color: #777; }
"""


def _link(url: str, text: str) -> str:
    return f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>'


def _row(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def _table(headers: list[str], rows: list[str]) -> str:
    if not rows:
        return '<p class="muted">None.</p>'
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    return f"<table><tr>{head}</tr>{''.join(rows)}</table>"


def _video_cell(result: MatchResult) -> str:
    video = result.video
    channel = f'<div class="muted">{escape(video.channel)}</div>' if video.channel else ""
    return _link(video.url, video.title or video.video_id) + channel


def _review_rows(results: list[MatchResult]) -> list[str]:
    return [
        _row([
            _video_cell(r),
            _link(r.track.url, r.track.label) if r.track else '<span class="muted">none</span>',
            escape(r.reason),
        ])
        for r in results if r.status is Status.REVIEW
    ]


def _matched_rows(results: list[MatchResult], outcomes: list[TargetOutcome]) -> list[str]:
    return [
        _row([_video_cell(r), _link(r.track.url, r.track.label)]
             + [escape(o.status(r.track.uri)) for o in outcomes])
        for r in results if r.status is Status.MATCHED
    ]


def _summary(results: list[MatchResult], outcomes: list[TargetOutcome], applied: bool) -> str:
    matched = sum(r.status is Status.MATCHED for r in results)
    verb = "added" if applied else "would add"
    lines = [f"{len(results)} videos: {matched} matched, {len(results) - matched} need review."]
    lines += [f"{o.label}: {verb} {len(o.to_add)}, {len(o.already)} already there." for o in outcomes]
    return "".join(f"<p>{escape(line)}</p>" for line in lines)


def render(results: list[MatchResult], outcomes: list[TargetOutcome], applied: bool, youtube_url: str) -> str:
    mode = "Changes applied" if applied else "Preview only: nothing was changed on Spotify"
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>YouTube to Spotify report</title><style>{_STYLE}</style></head>
<body>
<h1>YouTube to Spotify report</h1>
<p>{_link(youtube_url, youtube_url)}</p>
<p><strong>{escape(mode)}</strong></p>
{_summary(results, outcomes, applied)}
<h2>Needs review</h2>
{_table(["YouTube video", "Closest Spotify result", "Why it was not added"], _review_rows(results))}
<h2>Matched</h2>
{_table(["YouTube video", "Spotify track"] + [o.label for o in outcomes], _matched_rows(results, outcomes))}
</body></html>
"""


def write(path: Path, results: list[MatchResult], outcomes: list[TargetOutcome], applied: bool, youtube_url: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(results, outcomes, applied, youtube_url), encoding="utf-8")
    return path
