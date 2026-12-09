"""
edits.py

The instructor's decisions after grading, kept apart from what the scanner
read: app_data/edits.json, an ordered list the Results tab adds to and
deletes from. apply() turns graded results into results with every edit
in, and outputs.write() builds the gradebook and Canvas file from those, so
deleting an edit undoes it. docs/dev/results-tab.md has the design.

Each edit is a dict with an id, a type, an optional note, and the time it
was made. The types, applied in this order:

  answer    version, row (the results row as the scanner read it),
            student_id (checked against that row), question, answer: the
            bubbles the instructor sees on the sheet, in the letters of the
            student's own version ('-' for none), where the reader got them
            wrong. Their cell is replaced and scored again; first, so a later
            version move carries it and every later edit scores it
  written   source or version and question (a written question), answer, and
            grade: 'full' or 'partial' accepts the answer and upgrades every
            student whose saved reading is exactly it; 'remove' takes it off
            the question's list and gives those students no credit, and
            'partial' on an answer that had full credit gives them half: a
            key error, corrected for everyone who wrote it. Before version,
            since the readings are keyed by the row the scanner read
  version   version and row (the student, as override identifies them, with
            student_id checked against that row), to: the version their sheet
            actually was, for a student who bubbled the wrong one. They move
            into that version's results, rescored against its key, as row
            '<version><row>' (B3 in version A), so the edits below that name
            the old row still find them
  key       version and question, keys [str] in the sheet's letters; or
            source (a bank question, on every version that printed it),
            keys in the bank's letters. also (bool): grade the question
            against keys, or against its own key and keys when also is set
  credit    source (a bank question, on every version that printed it) or
            version and question; action 'full' (everyone given it earns its
            points), 'drop' (out of the points possible), or 'points' with
            points (a new value, partial credit scaled with it)
  override  version, row (the results row), student_id (checked against
            that row), question, points: one student's points on one question
  adjust    version ('' for the whole class), points: added to every total;
            the latest for a version replaces any before it

The file also records which edits the gradebook and Canvas file were last
written with, so the tab can say when they are out of date.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd

import grade_functions
import outputs
from ocr import exact_match

EDITS = 'edits.json'
TYPES = ('answer', 'written', 'version', 'key', 'credit', 'override', 'adjust')

# Scoring for results graded before the grading record kept its settings:
# the Scan tab's defaults (docs/dev/results-tab.md, default 4)
DEFAULT_SETTINGS = {'partial': False, 'strictness': 0.5,
                    'bubble_points': 1, 'written_points': 2}


def path(outdir) -> Path:
    return outputs.app_data(outdir) / EDITS


def load(outdir) -> list[dict]:
    try:
        data = json.loads(path(outdir).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [e for e in data.get('edits', []) if e.get('type') in TYPES]


def _read(outdir) -> dict:
    try:
        data = json.loads(path(outdir).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(outdir, edits: list[dict]) -> None:
    data = {**_read(outdir), 'edits': edits}
    path(outdir).write_text(json.dumps(data, indent=2), encoding='utf-8')


def _digest(edits: list[dict]) -> str:
    """What the edits do, so a changed note is not a change to export."""
    bare = [{k: v for k, v in e.items() if k != 'note'} for e in edits]
    return hashlib.sha1(json.dumps(bare, sort_keys=True).encode()).hexdigest()


def mark_exported(outdir, edits: list[dict]) -> None:
    """Record that the gradebook and Canvas file now carry these edits."""
    data = _read(outdir)
    if not data and not edits:
        return                      # nothing to record, and no file to make
    data.setdefault('edits', [])
    data['exported'] = _digest(edits)
    path(outdir).write_text(json.dumps(data, indent=2), encoding='utf-8')


def unexported(outdir) -> bool:
    """True when the edits differ from those last written to the gradebook
    and Canvas file. A folder whose files were never written with edits
    counts as exported only while it has none."""
    data = _read(outdir)
    return _digest(load(outdir)) != data.get('exported', _digest([]))


def make(type_: str, note: str = '', **fields) -> dict:
    """A new edit, with its id and time filled in."""
    assert type_ in TYPES, type_
    return {'id': uuid.uuid4().hex[:12], 'type': type_, **fields, 'note': note,
            'time': datetime.now().isoformat(timespec='seconds')}


def set_aside(outdir, when: str | None = None) -> Path | None:
    """Move a folder's edits out of the way, for a new scan into it: they
    were made against sheets that are no longer its results. when names
    the file, so it matches the scan's set-aside alerts."""
    p = path(outdir)
    if not p.exists():
        return None
    dest = p.with_name(f'edits_replaced_{when or time.strftime("%Y%m%d-%H%M%S")}.json')
    p.rename(dest)
    return dest


def adjustments(edits: list[dict]) -> dict:
    """{version: points added}, '' for the whole class; the latest wins."""
    out = {}
    for e in edits:
        if e['type'] == 'adjust':
            out[e.get('version', '')] = float(e.get('points') or 0)
    return {v: p for v, p in out.items() if p}


def apply(graded: list[outputs.Graded], edits: list[dict]
          ) -> tuple[list[outputs.Graded], list[str]]:
    """Copies of graded with the written, version, key, credit, and override edits in,
    and a note for every edit that matched nothing. The inputs are left
    alone."""
    out = [copy.deepcopy(g) for g in graded]
    by_version = {g.version: g for g in out}
    problems = []
    moved = {}                      # {(version, row) as scanned: (version, row) now}
    for kind in ('answer', 'written', 'version', 'key', 'credit', 'override'):
        for e in (e for e in edits if e['type'] == kind):
            if kind == 'version':
                ok = _version(e, out, by_version)
                if ok:
                    moved[(e['version'], str(e['row']))] = (e['to'], moved_row(e))
            elif kind == 'override':
                ok = _override(e, out, by_version, moved)
            else:
                ok = {'answer': _answer, 'written': _written, 'key': _key,
                      'credit': _credit}[kind](e, out, by_version)
            if not ok:
                problems.append(f'{kind} edit {e["id"]} matched nothing: {_describe(e)}')
    return out, problems


def _describe(e: dict) -> str:
    return ', '.join(f'{k}={v}' for k, v in e.items() if k not in ('id', 'type', 'time', 'note'))


def _settings(g: outputs.Graded) -> dict:
    return {**DEFAULT_SETTINGS, **(g.settings or {})}


def _rescore(g: outputs.Graded, col: str, rows=None) -> None:
    """Score every student given col again (or just rows), against its
    accepted keys."""
    s = _settings(g)
    keys = g.accepted.get(col) or [g.df.loc['0', col]]
    pts = g.possible.get(col)
    if pts is None:
        pts = s['written_points'] if keys[0] == 'CC' else s['bubble_points']
    for r in g.students if rows is None else rows:
        if g.asked(r, col):
            g.pts.loc[r, col] = grade_functions.score_answer(
                g.df.loc[r, col], keys, pts, s['partial'], s['strictness'])[0]


def moved_row(e: dict) -> str:
    """The row a version edit gives the student in the version they move to:
    the version they were read in and their old row, which cannot collide
    with the target's own rows (those are plain numbers)."""
    return f'{e["version"]}{e["row"]}'


def _student_matches(g: outputs.Graded, row: str, e: dict) -> bool:
    """False when the edit names a student ID that is not the row's."""
    sid = g.df.loc[row, 'studentID'] if 'studentID' in g.df.columns else None
    return not e.get('student_id') or str(e['student_id']) == ('' if pd.isna(sid) else str(sid))


def _version(e, out, by_version) -> bool:
    src, dst = by_version.get(e.get('version', '')), by_version.get(e.get('to', ''))
    row = str(e.get('row'))
    if src is None or dst is None or src is dst or row not in src.students:
        return False
    new = moved_row(e)
    if new in dst.df.index or not _student_matches(src, row, e):
        return False
    # The versions' results normally share their question columns; where
    # they do not, a column the source lacked is left empty (not asked)
    for name in ('df', 'pts'):
        mine, theirs = getattr(src, name), getattr(dst, name)
        moving = mine.loc[[row]].reindex(columns=theirs.columns)
        moving.index = [new]
        setattr(dst, name, pd.concat([theirs, moving]))
        setattr(src, name, mine.drop(index=row))
    for col in dst.possible:
        _rescore(dst, col, [new])
    return True


def _targets(e, out, by_version) -> list[tuple[outputs.Graded, str]]:
    """Where an edit aimed at a question lands: every version that printed
    its bank question, or the one version and column it names."""
    if e.get('source'):
        return [(g, c) for g in out for c, src in g.sources.items()
                if src == e['source'] and c in g.df.columns]
    g = by_version.get(e.get('version', ''))
    return [(g, e.get('question'))] if g is not None and e.get('question') in g.df.columns else []


def _written(e, out, by_version) -> bool:
    answer, grade = e.get('answer', ''), e.get('grade')
    targets = [(g, c) for g, c in _targets(e, out, by_version) if g.df.loc['0', c] == 'CC']
    if not answer or grade not in ('full', 'partial', 'remove'):
        return False
    # The versions share one list on the tab, so whether the key gave this
    # answer full credit is asked of the question, not of each version
    was_full = any(exact_match(answer, g.open_answers.get(c, [])) for g, c in targets)
    for g, col in targets:
        # An answer is on one list at most: it moves if it was on the other
        full = [a for a in g.open_answers.get(col, []) if not exact_match(a, [answer])]
        partial = [a for a in g.open_partial.get(col, []) if not exact_match(a, [answer])]
        g.open_answers[col], g.open_partial[col] = full, partial
        if grade != 'remove':
            (full if grade == 'full' else partial).append(answer)
        students = set(g.students)
        for row, reading in g.transcriptions.get(col, {}).items():
            if row in students and g.asked(row, col) and exact_match(reading[0], [answer]):
                cell = _regraded(g.df.loc[row, col], reading[0], grade, was_full)
                if cell:
                    g.df.loc[row, col] = cell
                    _rescore(g, col, [row])
    return bool(targets)


def _regraded(cell, reading: str, grade: str, was_full: bool) -> str | None:
    """The new cell of a student who wrote exactly a written edit's answer, or
    None when it stays. A key error comes off everyone who wrote the answer;
    otherwise an edit only raises a grade."""
    now = str(cell)[:2]
    lowered = 'XX' if grade == 'remove' else 'CX' if grade == 'partial' and was_full and now == 'CC' else None
    if lowered:
        return f'{lowered}: {reading}' if now != lowered else None
    accepted = ([reading], []) if grade == 'full' else ([], [reading])
    return grade_functions.upgraded_cell(cell, reading, *accepted)


def _key(e, out, by_version) -> bool:
    keys = [k for k in e.get('keys', []) if k]
    # By source, the keys are in the bank's letters: put them into each sheet's own
    targets = [(g, c, [g.sheet_letters(c, k) for k in keys] if e.get('source') else keys)
               for g, c in _targets(e, out, by_version)]
    if not keys:
        return False
    done = False
    for g, col, sheet_keys in targets:
        if g.df.loc['0', col] == 'CC':
            continue                # written answers have their own edit
        original = g.accepted.get(col) or [g.df.loc['0', col]]
        if not grade_functions.graded_key(original[0]):
            original = []
        g.accepted[col] = list(dict.fromkeys((original if e.get('also') else []) + sheet_keys))
        g.df.loc['0', col] = g.accepted[col][0]
        if col not in g.possible:
            g.possible[col] = float(_settings(g)['bubble_points'])
        _rescore(g, col)
        done = True
    return done


def _credit(e, out, by_version) -> bool:
    targets = [(g, c) for g, c in _targets(e, out, by_version) if c in g.possible]
    action = e.get('action')
    for g, col in targets:
        if action == 'full':
            for r in g.students:
                if g.asked(r, col):
                    g.pts.loc[r, col] = g.possible[col]
        elif action == 'drop':
            # Out of the totals and the points possible alike; the points
            # column is zeroed so the gradebook's SUM agrees
            for r in g.students:
                if g.asked(r, col):
                    g.pts.loc[r, col] = 0.0
            del g.possible[col]
            g.dropped.add(col)
        elif action == 'points':
            new, old = float(e.get('points', 0)), g.possible[col]
            for r in g.students:
                if g.asked(r, col):
                    g.pts.loc[r, col] = g.earned(r, col) * new / old if old else 0.0
            g.possible[col] = new
        else:
            return False
    return bool(targets)


def _answer(e, out, by_version) -> bool:
    g, col, row = by_version.get(e.get('version', '')), e.get('question'), str(e.get('row'))
    if (g is None or col not in g.df.columns or row not in g.students
            or not g.asked(row, col) or str(g.df.loc['0', col]) == 'CC'):
        return False
    if not _student_matches(g, row, e):
        return False
    g.df.loc[row, col] = e.get('answer') or '-'
    if col in g.possible:
        _rescore(g, col, [row])
    return True


def _override(e, out, by_version, moved=None) -> bool:
    version, row = (moved or {}).get((e.get('version', ''), str(e.get('row'))),
                                     (e.get('version', ''), str(e.get('row'))))
    g, col = by_version.get(version), e.get('question')
    if (g is None or col not in g.df.columns or col in g.dropped
            or row not in g.students or not g.asked(row, col)):
        return False
    if not _student_matches(g, row, e):
        return False
    g.pts.loc[row, col] = float(e.get('points', 0))
    return True
