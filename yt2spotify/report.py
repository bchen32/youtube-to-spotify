"""
A self-contained HTML page with clickable links:

- "Needs review": every video that was not matched, with the closest Spotify
  result (if any) and why it was not accepted, for a person to check by hand.
- "Corrections": every video decided by the corrections file (a chosen track
  or a skip) with its reason, so those decisions can be checked.
- "Matched": every rule match that was (or will be) added to at least one
  target, and what happened to it in each target, for spot-checking.
- "Already there": rule matches that every target already had.
"""

from html import escape
from pathlib import Path

from yt2spotify.models import MatchResult, Source, Status
from yt2spotify.sync import TargetOutcome

STYLE = """
body { font-family: system-ui, sans-serif; margin: 2rem; color: #222; }
table { border-collapse: collapse; width: 100%; margin-bottom: 2rem; }
th, td { text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid #ddd; vertical-align: top; }
th { background: #f4f4f4; }
.muted { color: #777; }
"""


def link(url: str, text: str) -> str:
    return f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(text)}</a>'


def row(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def table(headers: list[str], rows: list[str]) -> str:
    if not rows:
        return '<p class="muted">None.</p>'
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    return f"<table><tr>{head}</tr>{''.join(rows)}</table>"


def _video_cell(result: MatchResult) -> str:
    video = result.video
    channel = f'<div class="muted">{escape(video.channel)}</div>' if video.channel else ""
    return link(video.url, video.title or video.video_id) + channel


def _review_rows(results: list[MatchResult]) -> list[str]:
    return [
        row([
            _video_cell(r),
            link(r.track.url, r.track.label) if r.track else '<span class="muted">none</span>',
            escape(r.reason),
        ])
        for r in results if r.status is Status.REVIEW
    ]


def _target_cells(result: MatchResult, outcomes: list[TargetOutcome]) -> list[str]:
    if result.status is not Status.MATCHED:
        return ["" for _ in outcomes]
    return [escape(o.status(result.track.uri)) for o in outcomes]


def _correction_rows(results: list[MatchResult], outcomes: list[TargetOutcome]) -> list[str]:
    return [
        row([
            _video_cell(r),
            link(r.track.url, r.track.label) if r.track else '<span class="muted">skipped</span>',
            escape(r.reason),
        ] + _target_cells(r, outcomes))
        for r in results if r.source is Source.CORRECTION
    ]


def _already_everywhere(result: MatchResult, outcomes: list[TargetOutcome]) -> bool:
    return bool(outcomes) and all(o.has(result.track.uri) for o in outcomes)


def _matched_rows(results: list[MatchResult], outcomes: list[TargetOutcome], already: bool) -> list[str]:
    """Rule matches that were (or will be) added somewhere, or, with already=True, the rest."""
    return [
        row([_video_cell(r), link(r.track.url, r.track.label)] + _target_cells(r, outcomes))
        for r in results
        if r.status is Status.MATCHED and r.source is Source.RULES
        and _already_everywhere(r, outcomes) == already
    ]


def _count(results: list[MatchResult], status: Status, source: Source | None = None) -> int:
    return sum(r.status is status and (source is None or r.source is source) for r in results)


def _summary(results: list[MatchResult], outcomes: list[TargetOutcome], applied: bool) -> str:
    verb = "added" if applied else "would add"
    lines = [
        f"{len(results)} videos: {_count(results, Status.MATCHED, Source.RULES)} matched by rules, "
        f"{_count(results, Status.MATCHED, Source.CORRECTION)} matched by corrections, "
        f"{_count(results, Status.SKIPPED)} skipped by corrections, "
        f"{_count(results, Status.REVIEW)} need review."
    ]
    lines += [f"{o.label}: {verb} {len(o.to_add)}, {len(o.already)} already there, "
              f"{len(o.other_release)} already there as another release." for o in outcomes]
    return "".join(f"<p>{escape(line)}</p>" for line in lines)


def render(results: list[MatchResult], outcomes: list[TargetOutcome], applied: bool, youtube_url: str) -> str:
    mode = "Changes applied" if applied else "Preview only: nothing was changed on Spotify"
    matched_headers = ["YouTube video", "Spotify track"] + [o.label for o in outcomes]
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>YouTube to Spotify report</title><style>{STYLE}</style></head>
<body>
<h1>YouTube to Spotify report</h1>
<p>{link(youtube_url, youtube_url)}</p>
<p><strong>{escape(mode)}</strong></p>
{_summary(results, outcomes, applied)}
<h2>Needs review</h2>
{table(["YouTube video", "Closest Spotify result", "Why it was not added"], _review_rows(results))}
<h2>Corrections</h2>
{table(["YouTube video", "Chosen Spotify track", "Reason"] + [o.label for o in outcomes], _correction_rows(results, outcomes))}
<h2>Matched</h2>
{table(matched_headers, _matched_rows(results, outcomes, already=False))}
<h2>Already there</h2>
{table(matched_headers, _matched_rows(results, outcomes, already=True))}
</body></html>
"""


def write(path: Path, results: list[MatchResult], outcomes: list[TargetOutcome], applied: bool, youtube_url: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(results, outcomes, applied, youtube_url), encoding="utf-8")
    return path
