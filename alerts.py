"""
alerts.py

The scanner's alerts as records the Results tab can review: which student,
which bubble row, and the scanned page to show. ALERT.txt is the list,
since every scan writes it; app_data/alerts.json, written by scans from
2026-12 on, adds what the text does not carry: the flagged bubble row's
place on the aligned page, and which results row each scan row was graded
as. A folder scanned before has only ALERT.txt, and the row's place is then
found by reading the page's layout again. No Tk here.
docs/dev/alert-review.md has the design.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field as _field
from pathlib import Path

ALERT_TXT = 'ALERT.txt'
ALERTS_JSON = 'alerts.json'
REVIEWED_JSON = 'reviewed.json'
APP_DATA = 'app_data'

# 'scan 12 (Last, First, ID 001234)' as _write_read_alerts names a student
_WHO = re.compile(r'scan (\d+) \((.*), ID ([^)]*)\)')
# What the grader writes for a question row read as blank:
# 'Name: LAST,FIRST, Lnumber: 0012 had no answer scanned for question Q012'
_NO_ANSWER = re.compile(r'^Name: (.*?), Lnumber: (.*?) had no answer scanned for question (Q\d{3})')
_CHECK = re.compile(r'^CHECK MARK: scan (\d+) \((.*), ID ([^)]*)\): (\S+) bubble (\S+) (.*?)\.?$')


@dataclass
class Alert:
    id: str                     # stable across openings: a digest of the line
    kind: str                   # CHECK MARK, NO ANSWER, LIGHT MARKS, ROSTER, MISSING VERSION, …
    text: str                   # the line as ALERT.txt has it
    scan: int | None = None     # the student's place in the scanned stack
    name: str = ''              # 'Last, First' as the scanner had it
    student_id: str = ''
    field: str = ''             # Q012, ID03, F1, V: the row a CHECK MARK is about
    label: str = ''             # the bubble in that row
    reason: str = ''
    # From alerts.json when the scan recorded it: the row's bubbles as
    # [label, x, y] on the aligned page, and the page's file name
    bubbles: list = _field(default_factory=list)
    page: str = ''

    @property
    def question(self) -> bool:
        """A CHECK MARK or NO ANSWER on a question row: the kinds with an answer to set."""
        return (self.kind in ('CHECK MARK', 'NO ANSWER')
                and re.fullmatch(r'Q\d{3}', self.field) is not None)


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:12]


def parse_line(line: str) -> Alert:
    line = line.strip()
    kind = line.split(':', 1)[0] if ':' in line and line.split(':', 1)[0].isupper() else 'ALERT'
    a = Alert(_digest(line), kind, line)
    m = _NO_ANSWER.match(line)
    if m:
        # No scan number in this line: the Results tab finds the sheet
        # through the student it names
        a.kind, a.field, a.reason = 'NO ANSWER', m[3], 'no answer scanned; read as blank'
        a.name, a.student_id = m[1].replace(',', ', ', 1), m[2]
        return a
    m = _CHECK.match(line)
    if m:
        a.scan, a.name, a.student_id = int(m[1]), m[2], m[3]
        a.field, a.label, a.reason = m[4], m[5], m[6]
        return a
    m = _WHO.search(line)
    if m:
        a.scan, a.name, a.student_id = int(m[1]), m[2], m[3]
        return a
    m = re.search(r'\bscans? (\d+)', line) or re.search(r'Student row (\d+)', line)
    if m:
        a.scan = int(m[1])
    m = re.search(r'Student row \d+ \(([^)]*)\)', line) or re.search(r'scan \d+ \(([^,)]*, [^)]*)\)', line)
    if m:
        a.name = m[1]
    return a


def _app_data(outdir) -> Path:
    return Path(outdir) / APP_DATA


def _recorded(outdir) -> dict:
    try:
        return json.loads((_app_data(outdir) / ALERTS_JSON).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def load(outdir) -> list[Alert]:
    """Every alert in ALERT.txt, once each (a rescan appends to the file),
    with what alerts.json recorded for it."""
    try:
        lines = (Path(outdir) / ALERT_TXT).read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []
    rec = {(r.get('scan'), r.get('field'), r.get('label')): r
           for r in _recorded(outdir).get('marks', [])}
    out, seen = [], set()
    for line in lines:
        if not line.strip() or line.strip() in seen:
            continue
        seen.add(line.strip())
        a = parse_line(line)
        r = rec.get((a.scan, a.field, a.label))
        if r:
            a.bubbles, a.page = r.get('bubbles', []), r.get('page', '')
        out.append(a)
    # A blank row with a light mark in it has a CHECK MARK already, which
    # says more: list that one alone
    checked = {(a.student_id, a.field) for a in out if a.kind == 'CHECK MARK'}
    return [a for a in out if a.kind != 'NO ANSWER' or (a.student_id, a.field) not in checked]


def scan_rows(outdir) -> dict:
    """{version: {results row: scan row}}, when the scan recorded it."""
    return _recorded(outdir).get('scan_rows', {})


# ── Written by the scanner ───────────────────────────────────────────────────

def stamp() -> str:
    """The time a scan started, as the set-aside files are named."""
    return time.strftime('%Y%m%d-%H%M%S')


def set_aside(outdir, when: str | None = None) -> list[Path]:
    """A new scan into the folder starts its alerts afresh. The earlier
    scan's ALERT.txt and which of its alerts were reviewed are kept in
    app_data/ as ALERT_replaced_<time>.txt and reviewed_replaced_<time>.json,
    the time the same as its set-aside edits, so each scan's alerts and
    what was done about them stay together. alerts.json, only geometry,
    is deleted. Returns the files kept."""
    when = when or stamp()
    data = _app_data(outdir)
    kept = []
    for src, name in ((Path(outdir) / ALERT_TXT, f'ALERT_replaced_{when}.txt'),
                      (data / REVIEWED_JSON, f'reviewed_replaced_{when}.json')):
        if src.exists():
            data.mkdir(parents=True, exist_ok=True)
            src.rename(data / name)
            kept.append(data / name)
    try:
        (data / ALERTS_JSON).unlink()
    except OSError:
        pass
    return kept


def record(outdir, marks: list[dict] | None = None, version: str | None = None,
           rows: dict | None = None, grids: dict | None = None) -> None:
    """Add to alerts.json: flagged marks ({scan, field, label, bubbles,
    page}); one version's {results row: scan row}; or each scan row's
    question grid, {scan: {code, columns}}, so any alert on it can be cut
    out, a NO ANSWER included."""
    data = _recorded(outdir)
    if marks:
        data.setdefault('marks', []).extend(marks)
    if rows is not None:
        data.setdefault('scan_rows', {})[version or ''] = {str(k): int(v) for k, v in rows.items()}
    if grids:
        data.setdefault('grids', {}).update({str(k): v for k, v in grids.items()})
    path = _app_data(outdir) / ALERTS_JSON
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding='utf-8')


# ── Reviewed ─────────────────────────────────────────────────────────────────

def reviewed(outdir) -> set[str]:
    try:
        return set(json.loads((_app_data(outdir) / REVIEWED_JSON).read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        return set()


def set_reviewed(outdir, alert_id: str, done: bool = True) -> None:
    ids = reviewed(outdir)
    (ids.add if done else ids.discard)(alert_id)
    (_app_data(outdir) / REVIEWED_JSON).write_text(json.dumps(sorted(ids)), encoding='utf-8')


# ── The page and the row on it ───────────────────────────────────────────────

def pages_per_student(outdir, students: int) -> int:
    """Pages per student, from the aligned pages and the students graded;
    1 when they do not divide evenly."""
    pages = [p for p in (_app_data(outdir) / 'aligned').glob('aligned_*.jpg')
             if p.stem != 'aligned_000']
    if students and pages and len(pages) % students == 0:
        return max(1, len(pages) // students)
    return 1


def page_path(outdir, a: Alert, pps: int = 1) -> Path | None:
    """The aligned image of the alert's sheet (its first page)."""
    aligned = _app_data(outdir) / 'aligned'
    if a.page and (aligned / a.page).exists():
        return aligned / a.page
    if a.scan is None:
        return None
    p = aligned / f'aligned_{(a.scan - 1) * pps + 1:03d}.jpg'
    return p if p.exists() else None


def bubble_row(a: Alert, gray=None, outdir=None) -> list:
    """The alert's row of bubbles as [(label, x, y)] on the aligned page:
    recorded with the alert, or from the sheet's grid as the scan recorded
    it, or from reading the page's layout. [] when none of these works: a
    sheet whose rows were grouped for one exam, scanned before the grids
    were recorded, has its grid only in the key."""
    if a.bubbles:
        return [tuple(b) for b in a.bubbles]
    if not a.field:
        return []
    import sheet_layout
    data = _recorded(outdir) if outdir is not None else {}
    grid = data.get('grids', {}).get(str(a.scan)) if a.scan is not None else None
    if grid:
        layout = (sheet_layout.keyed_layout(grid['columns']) if grid.get('columns')
                  else sheet_layout.LAYOUTS.get(grid.get('code'), sheet_layout.CLASSIC))
    elif gray is None:
        return []
    else:
        layout = sheet_layout.detect_layout(gray)
        if layout is sheet_layout.V2_KEYED:
            return []
    if gray is not None:
        layout = sheet_layout.with_id_length(layout, gray)
    for rows in (layout.questions, layout.id_digits, layout.name_rows, layout.version):
        if a.field in rows:
            return list(rows[a.field])
    return []



def crop(image, row: list, label: str = '', context: int = 2):
    """The part of a page around a bubble row, with `context` rows above and
    below, and where the flagged bubble now sits in it: (image, (x, y)) or
    (image, None). image is a PIL image; row as bubble_row gives it."""
    if not row:
        return image, None
    xs, ys = [b[1] for b in row], [b[2] for b in row]
    horizontal = max(xs) - min(xs) >= max(ys) - min(ys)
    pad = 30 * context + 18
    if horizontal:
        # The question number is printed left of bubble A
        box = (min(xs) - 75, min(ys) - pad, max(xs) + 30, max(ys) + pad)
    else:
        box = (min(xs) - pad, min(ys) - 30, max(xs) + pad, max(ys) + 30)
    box = tuple(int(round(v)) for v in (max(0, box[0]), max(0, box[1]),
                                        min(image.width, box[2]), min(image.height, box[3])))
    hit = next(((b[1] - box[0], b[2] - box[1]) for b in row if b[0] == label), None)
    return image.crop(box), hit
