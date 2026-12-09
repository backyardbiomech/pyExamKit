"""
exam_folder.py

The shape of an exam's folder on disk, and the command that tidies an old one
into it. docs/dev/folder-layout-proposal.md records why it looks this way.

    Exam_1/
    ├── Exam_1.exam.json     the config: what Load Config opens (written exams)
    ├── 0-source/            what you write for this exam only, with its images
    ├── 1-print/             what goes to the copier, and what it is made from
    ├── 2-keys/              what the Scan tab loads as the key
    ├── 3-scans/             every stack for the exam: the main scan, a makeup
    └── 4-results/<scan>/    one results folder per scan file, named after it

A question bank shared by several exams stays outside, in its own folder,
and the config points at it. A scan anywhere else writes
ExamScanner_outputs/<scan>/ beside itself. A
folder an older version left flat (Exam_1/ holding every file at its top, an
ExamScanner_outputs/ with app_data/ directly inside) keeps being written flat,
so no folder is ever half in each shape; tidy() converts one.

Run `python exam_folder.py tidy <folder>` to see what tidying would move, and
add --yes to move it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

SOURCE = '0-source'
PRINT, KEYS, SCANS, RESULTS = '1-print', '2-keys', '3-scans', '4-results'
STAGES = (PRINT, KEYS, SCANS, RESULTS)       # made for every exam; SOURCE only when used
LOOSE_RESULTS = 'ExamScanner_outputs'
APP_DATA = 'app_data'           # same as outputs.APP_DATA; outputs imports pandas
TIDY_LOG = 'tidy_log.txt'
SCAN_TYPES = ('.pdf', '.jpg', '.jpeg')


# ── Recognizing folders ─────────────────────────────────────────────────────

def is_exam_folder(folder) -> bool:
    """An exam folder holds a config (a written exam, old or new) or the
    stage folders a scan reads from (a practical has no config)."""
    f = Path(folder)
    if not f.is_dir():
        return False
    return ((f / KEYS).is_dir() or (f / SCANS).is_dir()
            or any(f.glob('*.exam.json')))


def exam_of(path) -> Path | None:
    """The exam folder a file or folder belongs to: itself, or the exam folder
    holding it within a few levels (3-scans/makeup/sheet.jpg is three)."""
    if not path:
        return None
    p = Path(path).expanduser()
    for candidate in [p, *p.parents][:4]:
        if is_exam_folder(candidate):
            return candidate
    return None


def is_flat_build(exam) -> bool:
    """A written exam built before stage folders: its keys or its exams sit at
    the top of the exam folder. A rebuild keeps writing there."""
    e = Path(exam)
    return any(e.glob('*_v?_key.csv')) or any(e.glob('*_v?.html'))


def exam_of_source(source) -> Path | None:
    """The exam folder a source written for one exam belongs to: the folder
    holding its 0-source/. None for a source anywhere else (a shared bank)."""
    if not source:
        return None
    folder = Path(source).expanduser().parent
    return folder.parent if folder.name == SOURCE else None


def has_results(folder) -> bool:
    return (Path(folder) / APP_DATA).is_dir()


# ── Where a scan's results go ───────────────────────────────────────────────

def _scans_root(folder: Path) -> tuple[Path, Path] | None:
    """(exam folder, 3-scans folder) when `folder` is an exam's 3-scans/ or a
    folder directly inside it; None otherwise."""
    for scans in (folder, folder.parent):
        if scans.name == SCANS and is_exam_folder(scans.parent):
            return scans.parent, scans
    return None


def in_exam_scans(path) -> bool:
    """True for a scan file inside an exam's 3-scans/ (or a folder in it)."""
    return _scans_root(Path(path).parent) is not None


def _results_name(files: list[Path], whole_folder: bool) -> str:
    first = files[0]
    if first.suffix.lower() == '.pdf':
        name = first.stem
    elif whole_folder:
        name = first.parent.name
    else:
        name = first.stem
    # A results folder named like a part of one would read as the flat shape
    return f'{name}_scan' if name in (APP_DATA, 'marked', 'aligned') else name


def results_dir(scan_files) -> Path:
    """The folder a scan's results go in.

    scan_files is the scan as chosen: one PDF, or one or more JPGs. Inside an
    exam's 3-scans/ the results go to <exam>/4-results/<name>/; anywhere else
    to ExamScanner_outputs/<name>/ beside the scan, except that an
    ExamScanner_outputs/ already holding an old run at its top is returned as
    it is. The name is the PDF's, the JPGs' folder's when the scan is every
    JPG in a folder, or else the first JPG's.
    """
    files = [Path(f) for f in ([scan_files] if isinstance(scan_files, (str, Path))
                               else scan_files)]
    folder = files[0].parent
    root = _scans_root(folder)
    if root:
        exam, scans = root
        jpgs_here = {p.name for p in folder.iterdir() if p.suffix.lower() in ('.jpg', '.jpeg')}
        whole = (folder != scans and files[0].suffix.lower() != '.pdf'
                 and {f.name for f in files} == jpgs_here)
        return exam / RESULTS / _results_name(files, whole)
    base = folder / LOOSE_RESULTS
    if has_results(base):
        return base
    # Outside an exam, one JPG chosen brings in its whole folder
    whole = len(files) == 1 and files[0].suffix.lower() != '.pdf'
    return base / _results_name(files, whole)


def home(outdir) -> Path:
    """The folder a results folder belongs to: the exam folder for
    4-results/<scan>/, the folder holding the scans otherwise. The exam's name
    falls back to this folder's name."""
    parent = Path(outdir).resolve().parent
    return parent.parent if parent.name in (RESULTS, LOOSE_RESULTS) else parent


def _scanned_at(folder: Path) -> float:
    manifest = folder / APP_DATA / 'outputs.json'
    try:
        return (manifest if manifest.exists() else folder / APP_DATA).stat().st_mtime
    except OSError:
        return 0.0


def results_folders(folder) -> list[Path]:
    """Every scan's results reachable from `folder`, newest scan first.

    `folder` may be one scan's results, a 4-results/ or ExamScanner_outputs/
    holding one per scan, an exam folder, or the folder holding a loose scan.
    """
    f = Path(folder)
    if not f.is_dir():
        return []
    if has_results(f):
        return [f]
    for name in (RESULTS, LOOSE_RESULTS):
        if (f / name).is_dir():
            found = results_folders(f / name)
            if found:
                return found
    subs = [d for d in f.iterdir() if d.is_dir() and has_results(d)]
    return sorted(subs, key=_scanned_at, reverse=True)


def scans_beside(outdir) -> list[Path]:
    """Every scan's results in the same 4-results/ or ExamScanner_outputs/ as
    `outdir`, newest first; just `outdir` for a flat one."""
    o = Path(outdir)
    if o.parent.name in (RESULTS, LOOSE_RESULTS):
        return results_folders(o.parent) or [o]
    return [o]


# ── The folder the app is working in ────────────────────────────────────────

def _settings() -> dict:
    import ai_ocr
    return ai_ocr.load_config()


def _save(data: dict) -> None:
    import ai_ocr
    try:
        ai_ocr.save_config(data)
    except OSError:
        pass        # remembering a folder is a convenience, never a failure


def current() -> Path | None:
    """The exam folder last worked in, kept across launches."""
    saved = _settings().get('last_exam_folder', '')
    return Path(saved) if saved and Path(saved).is_dir() else None


def set_current(path) -> Path | None:
    """Remember the exam folder `path` belongs to, if it belongs to one."""
    exam = exam_of(path)
    if exam:
        _save({'last_exam_folder': str(exam.resolve())})
    return exam


def start_in(stage: str = '') -> str | None:
    """Where a file dialog should open: the current exam's stage folder, the
    exam folder when the stage is missing (an old flat exam), else None."""
    exam = current()
    if not exam:
        return None
    if stage and (exam / stage).is_dir():
        return str(exam / stage)
    return str(exam)


def last_roster() -> str:
    saved = _settings().get('last_roster', '')
    return saved if saved and Path(saved).is_file() else ''


def remember_roster(path: str) -> None:
    _save({'last_roster': str(path or '')})


def _rosters_in(folder: Path) -> list[Path]:
    """The rosters at the top of one folder: the CSVs named for a roster,
    or failing those, every CSV the roster reader accepts. Keys are never
    candidates."""
    csvs = sorted(p for p in folder.glob('*.csv')
                  if p.is_file() and not p.name.endswith('_key.csv'))
    named = [p for p in csvs if 'roster' in p.name.lower()]
    if named:
        return named
    import roster
    found = []
    for p in csvs:
        try:
            roster.load_roster(p)
        except (roster.RosterError, ValueError, IndexError):
            continue
        found.append(p)
    return found


def roster_for(exam) -> tuple[Path | None, str]:
    """The class roster for an exam folder, and a note for the log: one in
    the exam folder itself, else one in the folder holding the exams (where
    a course's roster for the term belongs). A folder with more than one
    leaves the choice to the user rather than guessing."""
    exam = Path(exam)
    for folder in (exam, exam.parent):
        found = _rosters_in(folder)
        if len(found) == 1:
            return found[0], ''
        if found:
            return None, (f'{len(found)} rosters in {folder.name}/ '
                          f'({", ".join(p.name for p in found)}); choose one with '
                          '"Choose roster…".')
    return None, ''


def keys_in(exam) -> list[Path]:
    """The key files a Scan tab should load for an exam folder: everything in
    2-keys/, or the keys at the top of an old flat build."""
    e = Path(exam)
    where = e / KEYS if (e / KEYS).is_dir() else e
    csvs = sorted(where.glob('*_key.csv'))
    if csvs:
        return csvs
    return sorted(where.glob('*_key.md'))


def waiting_scans(exam) -> list[Path]:
    """Scan files at the top of 3-scans/ with no results yet."""
    scans = Path(exam) / SCANS
    if not scans.is_dir():
        return []
    return [p for p in sorted(scans.iterdir())
            if p.suffix.lower() == '.pdf' and not has_results(results_dir([p]))]


# ── Starting a new exam ─────────────────────────────────────────────────────

TEMPLATES = Path(__file__).parent / 'templates'


def create(location, title: str, practical: bool = False) -> tuple[Path, Path]:
    """Make an exam folder for `title` inside `location`, with its stage
    folders and a starter source file to write the questions in.

    The starter goes in 0-source/, since it is written for this exam. A
    written exam gets <Title>_questions.md, a bank of example questions,
    and a config naming it as the exam's source, so Load Config (or the
    Build Exam tab, which New exam fills in) is ready to build. A practical
    gets <Title>.md, a source with two example stations, and an images/
    folder beside it. Returns (exam folder, starter file). Raises ValueError
    when the title is blank or the folder already holds something.
    """
    from renderer import safe_name
    title = title.strip()
    if not title:
        raise ValueError('Give the exam a title.')
    exam = Path(location).expanduser() / safe_name(title)
    if exam.exists() and any(exam.iterdir()):
        raise ValueError(f'{exam} already exists and is not empty. Choose another title '
                         'or location.')
    for stage in STAGES:
        (exam / stage).mkdir(parents=True, exist_ok=True)
    stem = safe_name(title)
    source = exam / SOURCE
    source.mkdir(exist_ok=True)
    if practical:
        starter = source / f'{stem}.md'
        text = (TEMPLATES / 'new_practical.md').read_text(encoding='utf-8')
        (source / 'images').mkdir(exist_ok=True)
    else:
        starter = source / f'{stem}_questions.md'
        text = (TEMPLATES / 'new_exam_questions.md').read_text(encoding='utf-8')
    starter.write_text(text.replace('{{title}}', title), encoding='utf-8')
    if not practical:
        from exam_builder import BuildConfig
        from exam_config import save_config
        # The Build Exam tab's own defaults: one version, nothing shuffled
        save_config(BuildConfig(title=title, course='', num_versions=1, shuffle_questions=False,
                                shuffle_answers=False, exact_file=starter), exam.parent,
                    exam / f'{stem}.exam.json')
    return exam, starter


# ── Tidying an old folder ───────────────────────────────────────────────────

@dataclass
class Plan:
    folder: Path                          # the exam folder after tidying
    moves: list[tuple[Path, Path]] = field(default_factory=list)
    makes: list[Path] = field(default_factory=list)       # empty stage folders
    copies: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)      # found, not moved, and why
    rename: tuple[Path, Path] | None = None               # <Title>_practical/ → <Title>/
    # The exam folder's contents moved up into the folder holding it, which
    # then is the exam folder: (exam folder, folder holding it)
    lift: tuple[Path, Path] | None = None
    # The config's paths pointed at the source's new place, after every move:
    # (config as it ends up, source's old folder, source's new folder)
    repoint: tuple[Path, Path, Path] | None = None

    @property
    def empty(self) -> bool:
        return not (self.moves or self.makes or self.copies or self.rename or self.lift)

    def describe(self) -> str:
        lines = []

        def rel(p: Path) -> str:
            base = self.folder.parent
            try:
                return str(p.relative_to(base))
            except ValueError:
                return str(p)
        for p in self.makes:
            lines.append(f'Make  {rel(p)}/')
        for src, dst in self.moves:
            lines.append(f'Move  {rel(src)}  →  {rel(dst)}')
        for src, dst in self.copies:
            lines.append(f'Copy  {rel(src)}  →  {rel(dst)}')
        if self.rename:
            lines.append(f'Then rename {self.rename[0].name}/ to {self.rename[1].name}/')
        if self.lift:
            lines.append(f'Then move everything in {self.lift[0].name}/ up into '
                         f'{self.lift[1].name}/, which becomes the exam folder, and remove '
                         f'the empty {self.lift[0].name}/')
        if self.repoint:
            lines.append(f'Then point {self.repoint[0].name} at the source in {SOURCE}/')
        for why in self.skipped:
            lines.append(f'Leave {why}')
        return '\n'.join(lines) if lines else 'Nothing to tidy: the folder is already in shape.'


def _recorded_titles(outputs_dir: Path) -> set[str]:
    """The key titles an outputs folder was graded against."""
    titles = set()
    for g in (outputs_dir / APP_DATA).glob('results*_grading.json'):
        try:
            t = json.loads(g.read_text(encoding='utf-8')).get('title', '')
        except (OSError, ValueError, AttributeError):
            continue
        if t:
            titles.add(t.strip())
    return titles


def _config_title(config: Path) -> str:
    try:
        return json.loads(config.read_text(encoding='utf-8')).get('title', '').strip()
    except (OSError, ValueError, AttributeError):
        return ''


def _claim_outputs(plan: Plan, beside: Path, title: str, siblings_titles: list[str],
                   exam: Path) -> None:
    """Move an ExamScanner_outputs/ (and its scan) found in `beside` into the
    exam when its recorded key title is this exam's and no other's."""
    out = beside / LOOSE_RESULTS
    if not out.is_dir():
        return
    if not has_results(out):
        if any(has_results(d) for d in out.iterdir() if d.is_dir()):
            plan.skipped.append(f'{out}: already one folder per scan; move the ones '
                                'for this exam into its 4-results/ by hand.')
        return
    recorded = _recorded_titles(out)
    if not recorded:
        plan.skipped.append(f'{out}: it does not record which exam it graded '
                            '(scanned before titles were kept). Move it by hand.')
        return
    if title not in recorded:
        return              # another exam's, silently: it is not this one's
    if siblings_titles.count(title) > 1:
        plan.skipped.append(f'{out}: more than one exam beside it is titled {title!r}.')
        return
    pdfs = [p for p in sorted(beside.iterdir()) if p.suffix.lower() == '.pdf'
            and not p.name.startswith('.')]
    scan = pdfs[0] if len(pdfs) == 1 and _looks_like_scan(pdfs[0]) else None
    name = scan.stem if scan else _safe(title)
    plan.moves.append((out, exam / RESULTS / name))
    if scan:
        plan.moves.append((scan, exam / SCANS / scan.name))
    elif pdfs:
        plan.skipped.append(f'{", ".join(p.name for p in pdfs)}: not sure which is the '
                            'scan; move it into 3-scans/ by hand.')


def _looks_like_scan(pdf: Path) -> bool:
    """A PDF beside a build is a scan unless the build made it."""
    return not re.search(r'_v[A-Z](_\w+)?\.pdf$|_answer_sheet\.pdf$|_form_\w+\.pdf$', pdf.name)


def _safe(title: str) -> str:
    from renderer import safe_name
    return safe_name(title)


def _plan_written(exam: Path, config: Path) -> Plan:
    plan = Plan(exam)
    title = _config_title(config)
    stem = config.name[:-len('.exam.json')]
    printed = [p for pat in (f'{stem}_v?.html', f'{stem}_v?_*.html', f'{stem}_v?.pdf',
                             f'{stem}_v?_*.pdf', f'{stem}_v?.md', f'{stem}_answer_sheet.pdf',
                             f'{stem}_v?_answer_sheet.pdf')
               for p in exam.glob(pat)]
    printed = sorted(set(printed))
    if (exam / 'images').is_dir():
        printed.append(exam / 'images')
    for p in printed:
        plan.moves.append((p, exam / PRINT / p.name))
    for k in sorted(exam.glob('*_key.csv')):
        plan.moves.append((k, exam / KEYS / k.name))
    parent = exam.parent
    siblings = [_config_title(c) for c in parent.glob('*/*.exam.json')]
    _claim_outputs(plan, parent, title, siblings, exam)
    _claim_outputs(plan, exam, title, [title], exam)
    _make_missing_stages(plan, exam)
    _plan_source(plan, exam, config)
    return plan


def _config_source(config: Path) -> Path | None:
    """The one source an exact-mode config builds from, None for pools."""
    try:
        data = json.loads(config.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if data.get('pools') or not data.get('exact_file'):
        return None
    p = Path(data['exact_file'])
    return p if p.is_absolute() else config.parent / p


def _source_images(source: Path) -> list[Path]:
    """The image files a written exam's source names, as they sit beside it."""
    from parser import parse_file
    try:
        questions, _ = parse_file(source)
    except Exception:
        return []
    named = set()
    for q in questions:
        named.update(q.image_paths)
        named.update(a.image_path for a in q.answers if a.image_path)
    return sorted(source.parent / n for n in named if (source.parent / n).is_file())


def _plan_source(plan: Plan, exam: Path, config: Path) -> None:
    """A source written for this exam alone, beside its folder or at its top,
    goes into 0-source/ with the images it names. When it sat in the folder
    holding the exam and nothing else there is an exam, that folder becomes
    the exam folder (plan.lift), ending FinalExam/Final_Exam/ nesting."""
    source = _config_source(config)
    if source is None or not source.is_file():
        return
    source = source.resolve()
    home = source.parent
    if home.name == SOURCE or home not in (exam.resolve(), exam.parent.resolve()):
        return              # already in place, or a bank kept elsewhere
    others = [c for c in home.glob('*.exam.json') if c.resolve() != config.resolve()] + \
             [c for c in home.glob('*/*.exam.json') if c.resolve() != config.resolve()]
    if any(_config_source(c) and _config_source(c).resolve() == source for c in others):
        plan.skipped.append(f'{source.name}: another exam builds from it too, so it stays '
                            'where it is, as a shared bank.')
        return
    dest = exam / SOURCE
    plan.moves.append((source, dest / source.name))
    printed_images = exam / 'images'
    for img in _source_images(source):
        rel = img.relative_to(home)
        if home == exam.resolve() and printed_images.resolve() in img.parents:
            plan.copies.append((img, dest / rel))     # its folder goes to 1-print/
        else:
            plan.moves.append((img, dest / rel))
    lifting = (home == exam.parent.resolve()
               and not any(is_exam_folder(d) for d in home.iterdir()
                           if d.is_dir() and d.resolve() != exam.resolve()))
    if lifting:
        clash = [p.name for p in exam.iterdir() if p.name != TIDY_LOG
                 and not p.name.startswith('.')
                 and (home / p.name).exists() and (home / p.name).resolve() != exam.resolve()]
        if clash:
            plan.skipped.append(f'moving {exam.name}/ up into {home.name}/: '
                                f'{", ".join(clash)} is in both.')
            lifting = False
    if lifting:
        plan.lift = (exam, home)
        plan.folder = home
        moving = {s.resolve() for s, _ in plan.moves}
        for p in sorted(home.iterdir()):
            if p.resolve() == exam.resolve() or p.resolve() in moving or p.name.startswith('.'):
                continue
            plan.skipped.append(f'{p.name}{"/" if p.is_dir() else ""}: not part of the build; '
                                'it stays at the top of the exam folder. Scans belong in '
                                f'{SCANS}/.')
    final = (home if lifting else exam) / config.name
    plan.repoint = (final, home, (home if lifting else exam) / SOURCE)


def _plan_practical(old: Path) -> Plan:
    """An old <Title>_practical/ folder. Every move is made inside it and the
    rename to <Title>/ comes last, so the plan's paths are the old folder's."""
    forms = sorted(old.glob('*_form_*.pdf'))
    stem = re.sub(r'_form_\w+\.pdf$', '', forms[0].name)
    new = old.parent / stem if old.name == f'{stem}_practical' else old
    plan = Plan(new)
    if new != old:
        if new.exists():
            plan.skipped.append(f'{old.name}/: {new.name}/ already exists beside it, so it '
                                'was not renamed or tidied. Rename one of them by hand.')
            return plan
        plan.rename = (old, new)
    for p in sorted(old.glob(f'{stem}_*.pdf')):
        dest = KEYS if p.name == f'{stem}_instructor_key.pdf' else PRINT
        plan.moves.append((p, old / dest / p.name))
    source = _practical_source(old.parent, stem)
    if source:
        plan.copies.append((source, old / KEYS / f'{stem}_key.md'))
        import practical
        title = practical.load(source).title.strip()
        _claim_outputs(plan, old.parent, title, [title], old)
    else:
        plan.skipped.append(f'the key copy: no practical source beside {old.name}/ has a '
                            'matching title. The source keeps working as the key where it is.')
    _make_missing_stages(plan, old)
    return plan


def _make_missing_stages(plan: Plan, exam: Path) -> None:
    filled = {d.parent for _, d in plan.moves + plan.copies}
    plan.makes += [exam / s for s in STAGES
                   if not (exam / s).exists() and exam / s not in filled]


def _practical_source(folder: Path, stem: str) -> Path | None:
    import practical
    for md in sorted(folder.glob('*.md')):
        try:
            if _safe(practical.load(md).title) == stem:
                return md
        except Exception:
            continue
    return None


def _plan_loose(out: Path) -> Plan:
    """A flat ExamScanner_outputs/ on its own: nest it under the scan's name."""
    plan = Plan(out)
    pdfs = [p for p in sorted(out.parent.iterdir()) if p.suffix.lower() == '.pdf']
    if len(pdfs) != 1:
        plan.skipped.append(f'{out.name}/: there is not exactly one scan PDF beside it to '
                            'name its folder after.')
        return plan
    inner = out / _results_name([pdfs[0]], False)
    for p in sorted(out.iterdir()):
        plan.moves.append((p, inner / p.name))
    return plan


def plan_tidy(folder, scan_name: str = '') -> Plan:
    """What tidying `folder` would do, without doing any of it.

    `folder` is an old flat exam folder (holding <Title>.exam.json), an old
    <Title>_practical/ folder, or a flat ExamScanner_outputs/. scan_name names
    the folder a flat ExamScanner_outputs/ is moved into when no single scan
    beside it gives the name.
    """
    f = Path(folder).expanduser().resolve()
    if not f.is_dir():
        raise ValueError(f'{f} is not a folder.')
    configs = sorted(f.glob('*.exam.json'))
    if configs:
        return _plan_written(f, configs[0])
    # The folder the exam was built in (FinalExam/ holding Final_Exam/)
    inner = sorted(f.glob('*/*.exam.json'))
    if len(inner) == 1:
        return _plan_written(inner[0].parent, inner[0])
    if any(f.glob('*_form_*.pdf')):
        return _plan_practical(f)
    if f.name == LOOSE_RESULTS or has_results(f):
        if has_results(f):
            plan = _plan_loose(f)
            if scan_name and plan.skipped:
                plan = Plan(f, moves=[(p, f / scan_name / p.name) for p in sorted(f.iterdir())])
            return plan
        return Plan(f)
    raise ValueError(f'{f.name} is not an exam folder: choose the folder holding the '
                     '.exam.json, a lab practical\'s folder, or an ExamScanner_outputs folder.')


def apply_tidy(plan: Plan) -> list[str]:
    """Carry out a plan. Every move is checked before any is made, nothing is
    ever overwritten, and each move is logged as it happens, so a tidy that
    stops partway is finished by running it again. Returns what was skipped."""
    problems, todo = [], []
    for src, dst in plan.moves:
        if not src.exists():
            problems.append(f'{src.name}: no longer there')
        elif dst.exists():
            problems.append(f'{src.name}: {dst} already exists')
        else:
            todo.append((src, dst))
    for src, _ in todo:
        if not _movable(src):
            raise OSError(f'{src} cannot be moved; is it open in another program? '
                          'Nothing was moved.')
    # Logged where the moves happen; a folder about to move up carries its log
    log = (plan.rename[0] if plan.rename else plan.lift[0] if plan.lift
           else plan.folder) / TIDY_LOG

    def note(line: str):
        with open(log, 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    for src, dst in todo:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        note(f'moved {src} -> {dst}')
    for src, dst in plan.copies:
        if dst.exists():
            problems.append(f'{dst.name}: already exists, not copied')
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.name.endswith('_key.md'):
            import practical
            dst.write_text(practical.key_copy_text(src, dst), encoding='utf-8')
        else:
            shutil.copy2(src, dst)
        note(f'copied {src} -> {dst}')
    for d in plan.makes:
        d.mkdir(parents=True, exist_ok=True)
    if plan.lift:
        exam, home = plan.lift
        clash = [p.name for p in exam.iterdir() if (home / p.name).exists()
                 and p.name != TIDY_LOG and not p.name.startswith('.')]
        if clash:
            problems.append(f'{exam.name}/ was not moved up: {", ".join(clash)} is already in '
                            f'{home.name}/')
        else:
            for p in sorted(exam.iterdir()):
                if p.name.startswith('.') and (home / p.name).exists():
                    # A hidden file the system makes in every folder (.DS_Store)
                    p.unlink() if p.is_file() else shutil.rmtree(p)
                    continue
                if p.name == TIDY_LOG and (home / TIDY_LOG).exists():
                    # One log: an earlier tidy's at the top, then this one's
                    with open(home / TIDY_LOG, 'a', encoding='utf-8') as fh:
                        fh.write(p.read_text(encoding='utf-8'))
                    p.unlink()
                    continue
                shutil.move(str(p), str(home / p.name))
            exam.rmdir()
            log = home / TIDY_LOG
            note(f'moved the contents of {exam} up into {home}')
    if plan.repoint:
        config, old, new = plan.repoint
        if not config.exists():         # the move up did not happen
            config = plan.lift[0] / config.name if plan.lift else config
            new = config.parent / SOURCE
        _repoint(config, old, new)
        note(f'pointed {config.name} at {new}')
    if plan.rename:
        old, new = plan.rename
        note(f'renamed {old} -> {new}')
        old.rename(new)
    return problems


def _repoint(config: Path, old: Path, new: Path) -> None:
    """Rewrite a config's paths into the source's old folder to its new
    one, stored relative to the config as a build now saves them."""
    from exam_config import _stored
    data = json.loads(config.read_text(encoding='utf-8'))
    old = old.resolve()

    def moved(text):
        # A relative path is already the config's own, and still right
        if not text or not Path(text).is_absolute():
            return text
        try:
            rest = Path(text).resolve().relative_to(old)
        except ValueError:
            return text             # somewhere else: a shared bank
        return _stored(new / rest, config.parent)
    data['exact_file'] = moved(data.get('exact_file'))
    data['output_folder'] = str(config.parent.parent)
    for v in data.get('versions', []):
        v['source_folder'] = moved(v.get('source_folder'))
        for q in v.get('questions', []):
            q['source_folder'] = moved(q.get('source_folder'))
    config.write_text(json.dumps(data, indent=2), encoding='utf-8')


def _movable(path: Path) -> bool:
    """False for a file another program holds open (Windows locks them)."""
    targets = [path] if path.is_file() else [p for p in path.rglob('*') if p.is_file()]
    for t in targets:
        try:
            os.rename(t, t)
        except OSError:
            return False
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='Tidy an old exam folder into stage folders.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('tidy', help='show (and with --yes, make) the moves')
    t.add_argument('folder', type=Path)
    t.add_argument('--yes', action='store_true', help='carry out the moves')
    t.add_argument('--scan-name', default='', help='name for a loose results folder')
    args = ap.parse_args(argv)
    try:
        plan = plan_tidy(args.folder, args.scan_name)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(plan.describe())
    if not args.yes or plan.empty:
        if not plan.empty:
            print('\nNothing moved. Run again with --yes to make these moves.')
        return 0
    for p in apply_tidy(plan):
        print(f'Skipped: {p}')
    print(f'\nDone. Each move is listed in {TIDY_LOG}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
