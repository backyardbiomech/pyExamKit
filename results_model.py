"""
results_model.py

What the Results tab shows, computed from a scan's outputs folder with its
edits applied: summary statistics before and after the adjustments, the
grade distribution, a row per question and per student. No Tk here, so it
is tested without a display; results_tab.py draws it. The numbers come from
analysis.py, the same definitions the gradebook's formulas use.
docs/dev/results-tab.md has the design.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

import alerts
import analysis
import edits
import exam_folder
import keyformat
import outputs
from ocr import exact_match


@dataclass
class Results:
    outdir: Path
    graded: list[outputs.Graded]        # with the edits applied
    edits: list[dict]
    problems: list[str]                 # edits that matched nothing
    adjust: dict                        # {version: points added}, '' the class
    items: outputs.ItemTable
    legacy: bool                        # scored before settings were recorded
    title: str = ''
    unexported: bool = False            # edits not yet in the gradebook and Canvas file
    _di: dict = field(default_factory=dict, repr=False)

    @property
    def scans(self) -> list[Path]:
        """Every scan's results beside these, newest first (a makeup's too)."""
        return exam_folder.scans_beside(self.outdir)

    @property
    def multi(self) -> bool:
        return len(self.graded) > 1

    def added(self, version: str) -> float:
        return outputs.adjustment(self.adjust, version)


def open_folder(outdir) -> Results:
    """One scan's results, edits applied. The folder may be the scan's own
    results folder, or anything holding it (4-results/, ExamScanner_outputs/,
    an exam folder, the folder holding a loose scan), which opens the newest
    scan there. Raises ValueError, saying what it looked for, when it holds no
    graded students."""
    outdir = Path(outdir)
    found = exam_folder.results_folders(outdir)
    if found:
        outdir = found[0]
    graded = [g for g in (outputs.load(p) for p in outputs.listed(outdir)) if g.students]
    if not graded:
        raise ValueError(why_empty(outdir))
    made = edits.load(outdir)
    applied, problems = edits.apply(graded, made)
    return Results(outdir, applied, made, problems, edits.adjustments(made),
                   outputs.item_table(applied), any(not g.settings for g in graded),
                   next((g.title for g in graded if g.title), ''),
                   edits.unexported(outdir))


def why_empty(outdir: Path) -> str:
    """What a folder that opened with nothing is missing. The tab reads a
    scan's results files in app_data/, never the gradebook."""
    looked = ('app_data/results.csv, or one results_versionA.csv, results_versionB.csv… '
              'per version')
    choose = ('Choose an exam folder, or a results folder a scan wrote: one in '
              '4-results or ExamScanner_outputs.')
    if not outdir.is_dir():
        return f'{outdir} is not a folder. {choose}'
    data = outdir / outputs.APP_DATA
    if not data.is_dir():
        return f'No results in {outdir}: it has no app_data folder, where a scan keeps {looked}. {choose}'
    try:
        named = json.loads((data / outputs.MANIFEST).read_text(encoding='utf-8'))['results']
    except (OSError, ValueError, KeyError, TypeError):
        named = []
    present = [p.name for p in outputs.listed(outdir)]
    if named and not present:
        msg = (f'No results in {outdir}: app_data/outputs.json names {", ".join(named)}, '
               'but none of them is in app_data. Were they moved or deleted?')
    elif present:
        msg = f'No graded students in {outdir}: {", ".join(present)} hold none.'
    else:
        msg = f'No results in {outdir}: looked for {looked}, and found none.'
    have = [n for n in (outputs.GRADEBOOK, outputs.CANVAS) if (outdir / n).exists()]
    if have:
        msg += (f' {" and ".join(have)} {"is" if len(have) == 1 else "are"} there, but the tab '
                'builds everything from the results files, not from those.')
    return msg


# ── Making edits ─────────────────────────────────────────────────────────────
# Each returns the folder's results opened again with the change saved.

def _same_target(a: dict, b: dict) -> bool:
    fields = ('source', 'version', 'question', 'row')
    return all(a.get(f) == b.get(f) for f in fields)


def add(res: Results, edit: dict) -> Results:
    """Save a new edit. It replaces any earlier edit it makes moot: a key or
    adjustment for the same target, an override of the same cell, a point
    value for the same question, a version change for the same student.
    Earlier edits that still count (also accept, full credit, drop) stay."""
    def moot(old: dict) -> bool:
        if old['type'] != edit['type'] or not _same_target(old, edit):
            return False
        if edit['type'] == 'key':
            return not edit.get('also')
        if edit['type'] == 'credit':
            return old.get('action') == edit.get('action')
        if edit['type'] == 'written':
            return exact_match(old.get('answer', ''), [edit['answer']])
        return True
    made = [e for e in res.edits if not moot(e)]
    clears = (edit['type'] == 'adjust' and not edit.get('points')) or (
        edit['type'] == 'version' and edit.get('to') == edit.get('version'))
    if not clears:
        made.append(edit)               # an adjustment of 0, or a move back, only clears the earlier one
    edits.save(res.outdir, made)
    new = open_folder(res.outdir)
    if edit['type'] == 'written':
        _write_answers_to_key_file(new)
    return new


def delete(res: Results, edit_ids) -> Results:
    ids = {edit_ids} if isinstance(edit_ids, str) else set(edit_ids)
    edits.save(res.outdir, [e for e in res.edits if e['id'] not in ids])
    new = open_folder(res.outdir)
    if any(e['id'] in ids and e['type'] == 'written' for e in res.edits):
        _write_answers_to_key_file(new)
    return new


def _write_answers_to_key_file(res: Results) -> None:
    """A lab practical's source file is its key: keep its answers current, so
    next year's practical starts with them. Only a practical's grading records
    a key_file. A file that cannot be written leaves the edit standing."""
    for path in outputs.listed(res.outdir):
        try:
            config = outputs.artifact_dir(path) / f'{path.stem}_openq_gradeconfig.json'
            if not config.exists():
                continue
            key_file = json.loads(config.read_text(encoding='utf-8')).get('key_file')
            if not key_file or not Path(key_file).exists():
                continue
            g = _version(res, outputs.version_of(path))
            data = keyformat.load_key_file(key_file)
            if not data:
                continue
            for qk, oq in data.get('open_questions', {}).items():
                oq['full'] = list(g.open_answers.get(qk, oq['full']))
                oq['partial'] = list(g.open_partial.get(qk, oq['partial']))
            keyformat.save_key_file(key_file, data)
        except (OSError, ValueError, StopIteration) as exc:
            print(f'[Results] Could not update the key file: {exc}', flush=True)


def set_note(res: Results, edit_id: str, note: str) -> Results:
    edits.save(res.outdir, [{**e, 'note': note} if e['id'] == edit_id else e
                            for e in res.edits])
    return open_folder(res.outdir)


def set_adjustments(res: Results, points: dict, note: str = '') -> Results:
    """{version: points added}, '' the class; only the changed ones are saved."""
    for version, pts in points.items():
        if float(pts) != res.adjust.get(version, 0):
            res = add(res, edits.make('adjust', note, version=version, points=float(pts)))
    return res


def parse_keys(text: str) -> list[str]:
    """Keys typed in the tab: 'C', or alternatives 'C, D' (also 'C or D').
    A select-all key is its letters together, 'AC'. Raises ValueError."""
    keys = []
    for part in re.split(r',|\bor\b', text, flags=re.IGNORECASE):
        part = re.sub(r'\s+', '', part).upper()
        if not part:
            continue
        if not re.fullmatch(r'[A-Z]+', part):
            raise ValueError(f'"{part}" is not a key: use letters, like C, or AC for '
                             'a select-all answer.')
        keys.append(''.join(sorted(set(part))))
    if not keys:
        raise ValueError('Type the key: a letter, like C.')
    return list(dict.fromkeys(keys))


def target(res: Results, q: Question) -> dict:
    """The fields that point an edit at a question: its bank question when
    the versions were matched by one, so it reaches every version."""
    if res.items.by_source:
        return {'source': q.label}
    version, col = q.cols[0]
    return {'version': version, 'question': col}


def key_edit(res: Results, q: Question, keys: list[str], also: bool, note: str = '') -> dict:
    """Keys in the bank's letters, as the Questions view shows them."""
    if q.written:
        raise ValueError('A written question\'s answers change on the Written view.')
    where = target(res, q)
    if 'version' in where:
        g = _version(res, where['version'])
        keys = [g.sheet_letters(where['question'], k) for k in keys]
    return edits.make('key', note, **where, keys=keys, also=also)


def credit_edit(res: Results, q: Question, action: str, points: float | None = None,
                note: str = '') -> dict:
    assert action in ('full', 'drop', 'points'), action
    extra = {}
    if action == 'points':
        if points is None or points < 0:
            raise ValueError('Points must be a number, 0 or more.')
        extra['points'] = float(points)
    return edits.make('credit', note, **target(res, q), action=action, **extra)


def override_edit(res: Results, version: str, row: str, question: str, points: float,
                  note: str = '') -> dict:
    if points < 0:
        raise ValueError('Points must be 0 or more.')
    g = _version(res, version)
    return edits.make('override', note, version=version, row=row,
                      student_id=_cell(g, row, 'studentID'), question=question,
                      points=float(points))


def answer_edit(res: Results, version: str, row: str, question: str, answer: str,
                note: str = '') -> dict:
    """What the student really bubbled, in their own version's letters, for
    a question the reader got wrong. Raises ValueError for anything but
    letters the question has; '' or '-' is a blank."""
    g = _version(res, version)
    if row not in g.students or question not in g.df.columns:
        raise ValueError(f'No answer {question} for that student.')
    if str(g.df.loc['0', question]) == 'CC':
        raise ValueError('A written answer is graded on the Written view.')
    letters = ''.join(sorted(set(answer.upper().replace('-', '').replace(' ', ''))))
    if letters and not letters.isalpha():
        raise ValueError('An answer is letters, like B or AC, or blank.')
    n = len(g.choices.get(question, '')) or 6
    bad = [ch for ch in letters if ord(ch) - ord('A') >= n]
    if bad:
        raise ValueError(f'{question} has choices A to {chr(ord("A") + n - 1)}.')
    sid = _cell(g, row, 'studentID')
    version, row = _scanned_place(res, version, row)
    return edits.make('answer', note, version=version, row=row, student_id=sid,
                      question=question, answer=letters or '-',
                      was=scanned_answer(res, version, row, question))


def _scanned_place(res: Results, version: str, row: str) -> tuple[str, str]:
    """Where the scanner read a student: a student moved to another version
    is answered there, since the answer edit runs before the move and
    travels with it."""
    moved = next((e for e in res.edits if e['type'] == 'version' and e.get('to') == version
                  and edits.moved_row(e) == row), None)
    return (moved['version'], str(moved['row'])) if moved is not None else (version, row)


def answer_correction(res: Results, version: str, row: str, question: str
                      ) -> tuple[str, dict | None]:
    """One student's answer to a question as the scanner read it, and the
    answer edit in force over it, if any."""
    v, r = _scanned_place(res, version, row)
    made = next((e for e in res.edits if e['type'] == 'answer' and e.get('version') == v
                 and str(e.get('row')) == r and e.get('question') == question), None)
    return scanned_answer(res, v, r, question), made


def scanned_answer(res: Results, version: str, row: str, question: str) -> str:
    """The answer as the scanner read it, before any answer edit."""
    path = next((p for p in outputs.listed(res.outdir)
                 if outputs.load(p).version == version), None)
    if path is None:
        return ''
    g = outputs.load(path)
    return _cell(g, row, question) if row in g.df.index else ''


def version_edit(res: Results, student: Student, to: str, note: str = '') -> dict:
    """Move a student to the version their sheet really was. The edit aims
    at where the scanner read them, so a later move of the same student
    replaces this one, and moving them back to that version clears it."""
    if to not in {g.version for g in res.graded}:
        raise ValueError(f'There is no version {to}: the versions are '
                         f'{", ".join(g.version for g in res.graded)}.')
    if to == student.version:
        raise ValueError(f'{student.name} is already scored as version {to}.')
    version = student.read_as or student.version
    row = student.row[len(student.read_as):]
    g = _version(res, student.version)
    return edits.make('version', note, version=version, row=row,
                      student_id=_cell(g, student.row, 'studentID'), to=to)


def overrides_on(res: Results, q: Question) -> list[dict]:
    """The overrides on a question, which a key change leaves standing."""
    cols = set(q.cols)
    return [e for e in res.edits if e['type'] == 'override'
            and (e.get('version'), e.get('question')) in cols]


def _version(res: Results, version: str) -> outputs.Graded:
    return next(g for g in res.graded if g.version == version)


def describe(res: Results, e: dict) -> str:
    """One edit, as the Edits view lists it."""
    def where():
        if e.get('source'):
            return e['source']
        q = e.get('question', '')
        return f'Version {e["version"]} {q}' if e.get('version') else q
    if e['type'] == 'written':
        return {'full': f'{where()}: also accept "{e.get("answer")}"',
                'partial': f'{where()}: half credit for "{e.get("answer")}"',
                'remove': f'{where()}: "{e.get("answer")}" taken off the answers'
                }.get(e.get('grade'), f'{where()}: {e.get("answer")}')
    if e['type'] == 'key':
        keys = ' or '.join(e.get('keys', []))
        return f'{where()}: also accept {keys}' if e.get('also') else f'{where()}: key changed to {keys}'
    if e['type'] == 'credit':
        return {'full': f'{where()}: full credit to everyone',
                'drop': f'{where()}: dropped',
                'points': f'{where()}: worth {_points(e.get("points", 0))}'
                }.get(e.get('action'), f'{where()}: {e.get("action")}')
    if e['type'] == 'version':
        # The student is in the version they were moved to, if the edit applied
        row = str(e.get('row'))
        who = row
        for v, r in ((e.get('to'), edits.moved_row(e)), (e.get('version'), row)):
            g = next((g for g in res.graded if g.version == v), None)
            if g is not None and r in g.df.index:
                last, first = _cell(g, r, 'LastName'), _cell(g, r, 'FirstName')
                who = f'{last}, {first}' if first else last
                break
        return f'{who}: version {e.get("version")} scored as version {e.get("to")}'
    if e['type'] == 'answer':
        g = next((g for g in res.graded if g.version == e.get('version', '')), None)
        row = str(e.get('row'))
        who = row
        if g is not None and row in g.df.index:
            last, first = _cell(g, row, 'LastName'), _cell(g, row, 'FirstName')
            who = f'{last}, {first}' if first else last
        was = f' (read as {e["was"]})' if e.get('was') else ''
        return f'{who}, {where()}: answer {e.get("answer")}{was}'
    if e['type'] == 'override':
        g = next((g for g in res.graded if g.version == e.get('version', '')), None)
        row = str(e.get('row'))
        who = row
        if g is not None and row in g.df.index:
            last, first = _cell(g, row, 'LastName'), _cell(g, row, 'FirstName')
            who = f'{last}, {first}' if first else last
        return f'{who}, {where()}: {_points(e.get("points", 0))}'
    pts = float(e.get('points') or 0)
    whom = 'Everyone' if not e.get('version') else f'Version {e["version"]}'
    return f'{whom}: {"+" if pts >= 0 else "−"}{_points(abs(pts))}'


def _num(x) -> str:
    x = round(float(x), 2)
    return f'{int(x)}' if x.is_integer() else f'{x:g}'


def _points(x) -> str:
    return f'{_num(x)} point{"" if float(x) == 1 else "s"}'


# ── Summary ──────────────────────────────────────────────────────────────────

@dataclass
class Column:
    label: str                  # 'All students' or 'Version A'
    possible: float | None      # None when the students' totals differ
    before: dict                # analysis.summary of the totals
    after: dict                 # and of the adjusted totals
    alpha: float | None


def _version_alpha(g: outputs.Graded) -> float | None:
    cols = [c for c, p in g.possible.items() if p > 0]
    items = [[g.earned(r, c) if g.asked(r, c) else None for r in g.students] for c in cols]
    return analysis.cronbach_alpha(items, [g.total(r) for r in g.students])


def _class_alpha(res: Results) -> float | None:
    """The whole class's alpha needs every version's questions matched,
    so it comes from the bank-question table, as the gradebook's does."""
    if not res.multi:
        return _version_alpha(res.graded[0])
    if not res.items.by_source:
        return None
    uids = [(g.version, r) for g in res.graded for r in g.students]
    items = []
    for it in res.items.items:
        got = {uid: earned for uid, _, earned, _ in it.responses}
        items.append([got.get(u) for u in uids])
    return analysis.cronbach_alpha(items, [res.items.totals[u] for u in uids])


def columns(res: Results) -> list[Column]:
    """The class, then each version when there are several."""
    def column(label, gs, alpha):
        totals = [g.total(r) for g in gs for r in g.students]
        adjusted = [g.total(r) + res.added(g.version) for g in gs for r in g.students]
        possibles = outputs.all_possible(gs)
        return Column(label, possibles.pop() if len(possibles) == 1 else None,
                      analysis.summary(totals), analysis.summary(adjusted), alpha)
    out = [column('All students', res.graded, _class_alpha(res))]
    if res.multi:
        out += [column(f'Version {g.version}', [g], _version_alpha(g)) for g in res.graded]
    return out


def grade_counts(res: Results) -> tuple[dict, dict]:
    """Students per band, unadjusted and adjusted, each student against the
    points possible on their own sheet."""
    before, after = [], []
    for g in res.graded:
        for r in g.students:
            before.append((g.total(r), g.points_possible(r)))
            after.append((g.total(r) + res.added(g.version), g.points_possible(r)))
    return analysis.band_counts(before), analysis.band_counts(after)


# ── Questions ────────────────────────────────────────────────────────────────

@dataclass
class Question:
    label: str                  # the bank question, or the sheet's number
    where: str                  # where it sat on each version: 'A3, B17'
    text: str
    key: str
    points: float
    written: bool
    n: int
    mean: float | None          # fraction of its points earned on average
    r: float | None             # corrected item-total correlation
    di: float | None            # Canvas's discrimination index
    counts: dict                # {choice: students}, in the bank's letters
    flagged: bool
    cols: list = field(default_factory=list)     # [(version, column)] it sat at
    options: list = field(default_factory=list)  # each choice's text in the bank's order

    def choice_text(self, letter: str) -> str:
        """What one of the bank's letters said, '' when the key did not record it."""
        i = ord(letter) - ord('A') if len(letter) == 1 else -1
        return self.options[i] if 0 <= i < len(self.options) else ''

    def labeled(self, letters: str) -> str:
        """Bank letters as 'C — the sarcoplasmic reticulum', or bare where the
        key recorded no text; a select-all answer carries each of its letters."""
        if self.written or not self.options:
            return letters
        return '; '.join(f'{ch} — {t}' if (t := self.choice_text(ch)) else ch for ch in letters)

    @property
    def labeled_key(self) -> str:
        return ' or '.join(self.labeled(k) for k in self.key.split(' or '))


def questions(res: Results) -> list[Question]:
    uids = list(res.items.totals)
    totals = [res.items.totals[u] for u in uids]
    out = []
    for it in res.items.items:
        st = outputs.item_stats(it, res.items.totals)
        got = {uid: earned for uid, _, earned, _ in it.responses}
        di = analysis.discrimination_index([got.get(u) for u in uids], totals, it.points)
        out.append(Question(it.label, ', '.join(it.where), it.text, it.key, it.points,
                            it.written, st['n'], st['mean'], st['r'], di,
                            _ordered(st['counts']),
                            st['r'] is not None and st['r'] < outputs.FLAG_BELOW,
                            list(it.cols), list(it.options)))
    return out


def _ordered(counts: dict) -> dict:
    """Choices A, B, C… in order, then Blank, then anything else."""
    letters = sorted(k for k in counts if re.fullmatch(r'[A-Z]', k))
    rest = sorted(k for k in counts if k not in letters and k != 'Blank')
    return {k: counts[k] for k in letters + rest + (['Blank'] if 'Blank' in counts else [])}


# ── Written questions ────────────────────────────────────────────────────────

@dataclass
class WrittenKey:
    answer: str
    grade: str                  # 'full' or 'partial'
    edit_id: str = ''           # the edit that added it; '' for an answer from the scan


@dataclass
class Reading:
    student: str                # 'Last, First'
    where: str                  # the sheet it was on: 'A3'
    text: str                   # the transcription, '' when there is none
    grade: str                  # 'Full', 'Half', 'None', or '' if not graded


def written_keys(res: Results, q: Question) -> list[WrittenKey]:
    """The answers a written question accepts, full credit first, combined
    across the versions that printed it. Each version was graded against its
    own key, so their lists can differ."""
    where = target(res, q)
    added = {e['answer']: e['id'] for e in res.edits
             if e['type'] == 'written' and e.get('grade') != 'remove' and _same_target(e, where)}
    out: list[WrittenKey] = []
    for grade, attr in (('full', 'open_answers'), ('partial', 'open_partial')):
        for version, col in q.cols:
            for answer in getattr(_version(res, version), attr).get(col, []):
                if not any(exact_match(k.answer, [answer]) for k in out):
                    out.append(WrittenKey(answer, grade, added.get(answer, '')))
    return out


def written_edit(res: Results, q: Question, answer: str, grade: str, note: str = '') -> dict:
    """Accept answer for a written question, at grade 'full' or 'partial', or
    with 'remove', take it off the list."""
    assert grade in ('full', 'partial', 'remove'), grade
    answer = ' '.join(answer.split())
    if not q.written:
        raise ValueError(f'{q.label} is not a written question.')
    if not answer:
        raise ValueError('Type the answer to accept.')
    if any(k.grade == grade and exact_match(k.answer, [answer]) for k in written_keys(res, q)):
        raise ValueError(f'"{answer}" is already on the list.')
    return edits.make('written', note, **target(res, q), answer=answer, grade=grade)


def remove_written(res: Results, q: Question, key: WrittenKey, note: str = '') -> Results:
    """Take an answer off a question's list. One added on this tab is undone,
    which puts its students back as the scan graded them; one from the scan
    was a key error, and everyone who wrote it exactly loses the credit."""
    if key.edit_id:
        return delete(res, key.edit_id)
    return add(res, written_edit(res, q, key.answer, 'remove', note))


def grades_changed(before: Results, after: Results, q: Question) -> int:
    """How many students' grades on q differ between two openings."""
    n = 0
    for version, col in q.cols:
        a, b = _version(before, version), _version(after, version)
        n += sum(str(a.df.loc[r, col])[:2] != str(b.df.loc[r, col])[:2]
                 for r in a.students if r in b.df.index)
    return n


def written_rows(res: Results, q: Question) -> list[Reading]:
    """What each student wrote on q as it was read, sorted by that reading so
    the same answer sits together."""
    moved = {(e['version'], str(e['row'])): (e['to'], edits.moved_row(e)) for e in res.edits
             if e['type'] == 'version'}
    labels = {'CC': 'Full', 'CX': 'Half', 'XX': 'None'}
    out = []
    for version, col in q.cols:
        for row, reading in _version(res, version).transcriptions.get(col, {}).items():
            v, r = moved.get((version, row), (version, row))
            if not any(g.version == v for g in res.graded):
                continue
            g = _version(res, v)
            if r not in g.students or not g.asked(r, col):
                continue
            last, first = _cell(g, r, 'LastName'), _cell(g, r, 'FirstName')
            out.append(Reading(f'{last}, {first}' if first else last,
                               f'{version}{outputs._qnum(col)}', reading[0] or '',
                               labels.get(_cell(g, r, col)[:2], '')))
    out.sort(key=lambda x: (not x.text, ' '.join(x.text.split()).lower(), x.student.lower()))
    return out


# ── Students ─────────────────────────────────────────────────────────────────

@dataclass
class Student:
    version: str
    row: str                    # the results row
    name: str                   # 'Last, First'
    student_id: str
    total: float
    adjusted: float
    possible: float
    read_as: str = ''           # the version whose sheet the scanner read, if moved from it


def _cell(g: outputs.Graded, r: str, c: str) -> str:
    if c not in g.df.columns or pd.isna(g.df.loc[r, c]):
        return ''
    return str(g.df.loc[r, c]).rstrip('-') if c in ('LastName', 'FirstName') else str(g.df.loc[r, c])


def students(res: Results) -> list[Student]:
    """Every student, sorted by name as in the Canvas file."""
    out = []
    moved = {(e['to'], edits.moved_row(e)): e['version'] for e in res.edits
             if e['type'] == 'version'}
    for g in res.graded:
        for r in g.students:
            last, first = _cell(g, r, 'LastName'), _cell(g, r, 'FirstName')
            out.append(Student(g.version, r, f'{last}, {first}' if first else last,
                               _cell(g, r, 'studentID'), g.total(r),
                               g.total(r) + res.added(g.version), g.points_possible(r),
                               moved.get((g.version, r), '')))
    out.sort(key=lambda s: (s.name.lower(), s.student_id))
    return out


@dataclass
class Answer:
    question: str               # the column on the student's sheet
    answer: str
    key: str
    earned: float | None        # None for a question not on their form
    possible: float | None      # None for an ungraded or dropped question
    overridden: bool = False    # its points set by hand
    # As printed on this student's version: their answer and the key with the
    # choice's own words where the key recorded them, and what the question
    # asked. The letters are the sheet's, not the bank's, which is the other
    # way round from the Questions view.
    answer_text: str = ''
    key_text: str = ''
    text: str = ''
    corrected: bool = False     # the answer set by hand over the scanner's reading


def answers(res: Results, version: str, row: str) -> list[Answer]:
    g = _version(res, version)
    # An override made before a student was moved names the row they came from
    scanned = next((e for e in res.edits if e['type'] == 'version' and e.get('to') == version
                    and edits.moved_row(e) == row), None)
    here = {(version, row)} | ({(scanned['version'], str(scanned['row']))} if scanned else set())
    set_by_hand = {e.get('question') for e in res.edits if e['type'] == 'override'
                   and (e.get('version'), str(e.get('row'))) in here}
    corrected = {e.get('question') for e in res.edits if e['type'] == 'answer'
                 and (e.get('version'), str(e.get('row'))) in here}
    out = []
    for c in g.q_cols:
        if not _graded(g, c):
            continue
        asked = g.asked(row, c)
        written = str(g.df.loc['0', c]) == 'CC'
        key = 'written' if written else g.key_label(c)
        answer = _cell(g, row, c)
        out.append(Answer(c, answer, key, g.earned(row, c) if asked else None,
                          g.possible.get(c), c in set_by_hand and c not in g.dropped,
                          answer if written else g.labeled(c, answer),
                          key if written else ' or '.join(
                              g.labeled(c, k) for k in key.split(' or ')),
                          g.texts.get(c, ''), c in corrected))
    return out


def _graded(g: outputs.Graded, col: str) -> bool:
    """A question the key grades, or one an edit dropped."""
    return col in g.possible or col in g.dropped


def marked_pages(res: Results, version: str, row: str) -> list[Path]:
    """The student's marked sheet pages. Their names end in the sheet's
    place in the stack, which a version's results do not record, so this
    matches on name and ID and can find two students' pages when both
    their names and IDs went unread."""
    g = next(g for g in res.graded if g.version == version)
    # As markSheets names them, an unread name included ('nan')
    base = '_'.join(re.sub(r'[^\w\-]', '_', str(g.df.loc[row, c] if c in g.df.columns else ''))
                    for c in ('LastName', 'FirstName', 'studentID'))
    return sorted((res.outdir / 'marked').glob(f'{base}_[0-9][0-9][0-9]*.jpg'))


# ── Alerts ───────────────────────────────────────────────────────────────────

def alert_student(res: Results, a) -> Student | None:
    """The student an alert is about, as the Students view lists them: by
    the scan's record of where each scan row was graded, else by ID, else by
    name. None when the alert names no one, or no one matches. A NO ANSWER
    alert, which has no scan number, is given its student's."""
    if a.scan is None and not (a.student_id or a.name):
        return None
    s = _alert_student(res, a)
    if s is not None and a.scan is None:
        a.scan = scan_of(res, s)
    return s


def scan_of(res: Results, s: Student) -> int | None:
    """A student's place in the scanned stack: from the scan's record, else
    from their marked sheet's name, which ends in it, else their results row
    on a single-version scan."""
    version, row = _scanned_place(res, s.version, s.row)
    for v, rows in alerts.scan_rows(res.outdir).items():
        if v == version and row in rows:
            return rows[row]
    for page in marked_pages(res, s.version, s.row):
        m = re.search(r'_(\d{3})(?:_p\d+)?$', page.stem)
        if m:
            return int(m[1])
    return int(row) if not res.multi and row.isdigit() else None


def _alert_student(res: Results, a) -> Student | None:
    everyone = students(res)
    moved = {(s.read_as, s.row[len(s.read_as):]): s for s in everyone if s.read_as}

    def at(version, row):
        return moved.get((version, row)) or next(
            (s for s in everyone if s.version == version and s.row == row), None)

    for version, rows in alerts.scan_rows(res.outdir).items():
        for row, scan in rows.items():
            if a.scan is not None and scan == a.scan:
                return at(version, row)
    sid = a.student_id.strip()
    if sid and '-' not in sid:
        same = [s for s in everyone if s.student_id == sid]
        if len(same) == 1:
            return same[0]
    # One version without a record: its results rows are the scan rows
    if not res.multi and a.scan is not None:
        s = at(res.graded[0].version, str(a.scan))
        if s is not None and (not sid or s.student_id == sid):
            return s
    def plain(n):
        return re.sub(r'[\s\-]', '', n).lower()
    name = plain(a.name)
    same = [s for s in everyone if name and plain(s.name) == name]
    return same[0] if len(same) == 1 else None


def alert_pages_per_student(res: Results) -> int:
    return alerts.pages_per_student(res.outdir, len(students(res)))
