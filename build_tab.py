"""
build_tab.py

customtkinter port of pyExamPaper's exam-builder window (its gui.py,
PySide6/Qt), as a fourth tab in pyExamKit's existing CTkTabview.
Reproduces its layout and behavior field-for-field. Deliberate departures
from the original: validation failures log to the shared status box
instead of a QMessageBox popup, and pool rows get their own remove button instead of
multi-select-then-batch-remove (customtkinter has no selectable-table
widget). The one popup is the yes/no before a build replaces an exam
already built under the same title, since that needs an answer rather
than a log line.

The pure functions below (compute_pool_totals, validate_build_fields,
build_config_from_fields) hold every piece of business logic and take
plain values, not widgets, so they're unit-testable without a live Tk
root — see tests/test_build_tab_logic.py.
"""
from __future__ import annotations

import dataclasses
import traceback
from pathlib import Path

import customtkinter as ctk
from tkinter import filedialog, messagebox

from exam_builder import (FONT_SIZES, BuildConfig, ExamBuilder, PoolConfig,
                          answer_sheet_for, slot_count)
from exam_config import load_config, load_versions, save_config
from exam_key_writer import answer_rows, save_key, sheet_columns
import answer_sheet
import browser_pdf
import exam_folder
import sheet_layout
from models import ExamVersion
from parser import parse_file
from qti_import import convert_qti_zip, peek_titles, summarize
from renderer import ExamRenderer, safe_name

VERSION_POSITION_LABELS = {'at end of exam': 'last', 'at start of exam': 'first'}
VERSION_POSITION_VALUES = {v: k for k, v in VERSION_POSITION_LABELS.items()}

# The printed answer sheet has six bubbles per question, A-F (dicts.py's
# coordinate tables, mirrored by init_functions.makeResDict), and the Scan
# Exams tab has key-file slots for those same six letters. A seventh version
# would need a bubble G that does not exist on paper and could not be graded,
# so the builder stops at F rather than producing an unscannable exam.
MAX_VERSIONS = 6


# ---------------------------------------------------------------------------
# Pure logic -- no widgets, so this half is unit-testable without a live Tk
# root. Mirrors ExamCreatorWindow/PoolTable in pyExamPaper's gui.py exactly.
# ---------------------------------------------------------------------------

def compute_pool_totals(rows: list[dict], default_points: float) -> tuple[int, float]:
    """rows: [{'count_text': str, 'points_text': str}, ...].

    Mirrors PoolTable.get_totals: bad '# to pull' text falls back to 10,
    bad or blank 'Pts/Q' text falls back to default_points. Purely
    arithmetic -- does not touch the 'in bank' count or the filesystem.
    """
    total_count = 0
    total_pts = 0.0
    for row in rows:
        try:
            count = int(row.get('count_text', '') or '0')
        except ValueError:
            count = 10
        pts_text = (row.get('points_text', '') or '').strip()
        if pts_text:
            try:
                pts = float(pts_text)
            except ValueError:
                pts = default_points
        else:
            pts = default_points
        total_count += count
        total_pts += count * pts
    return total_count, total_pts


def build_folder(output_folder: str, title: str, source=None) -> Path:
    """The exam folder one build writes into: the one holding the source's
    0-source/ when the source was written for this exam, else the chosen
    folder, then the exam title."""
    return exam_folder.exam_of_source(source) or Path(output_folder) / safe_name(title.strip())


def stage_dirs(output_folder: str, title: str, source=None) -> tuple[Path, Path]:
    """(where the printed files go, where the keys go) for a build: 1-print/
    and 2-keys/ of the exam folder, or the exam folder itself for an exam
    built before stage folders, so one exam is never half in each layout."""
    exam = build_folder(output_folder, title, source)
    if exam_folder.is_flat_build(exam):
        return exam, exam
    return exam / exam_folder.PRINT, exam / exam_folder.KEYS


def config_file(output_folder: str, title: str, source=None) -> Path:
    """The .exam.json a build writes, which records the exam as printed."""
    return build_folder(output_folder, title, source) / f'{safe_name(title.strip())}.exam.json'


def previous_build_files(output_folder: str, title: str, source=None) -> list[Path]:
    """The files an earlier build under this title left: exams, PDFs, markdown, keys, config.

    Removed before a replacing build, so a version the new build doesn't
    make (a vC key from a three-version build, now two) can't be scanned
    against by mistake. images/ is left alone: it may be a bank's own
    folder, and the renderer never overwrites an image in it.
    """
    folder = build_folder(output_folder, title, source)
    stem = safe_name(title.strip())
    # Both layouts, so a build that switches from one to the other cannot
    # leave an old key behind to be scanned against
    where = (folder, folder / exam_folder.PRINT, folder / exam_folder.KEYS)
    found = {p for pattern in (f'{stem}_v?.html', f'{stem}_v?_*.html',
                               f'{stem}_v?.pdf', f'{stem}_v?_*.pdf',
                               f'{stem}_v?.md', f'{stem}_v?_key.csv',
                               f'{stem}_answer_sheet.pdf', f'{stem}_v?_answer_sheet.pdf')
             for d in where for p in d.glob(pattern)}
    config = config_file(output_folder, title, source)
    return sorted(found | ({config} if config.exists() else set()))


def write_answer_sheets(versions: list[ExamVersion], output_path: Path,
                        heading: str) -> tuple[dict[str, dict], list[str]]:
    """Draw the answer sheet(s) for a build.

    Written (SA) questions get numbered boxes on the sheet, and ordering,
    matching, and dropdown questions get their rows set off by gaps. When
    every version puts them in the same rows, one sheet serves all versions;
    otherwise each version gets its own sheet, labeled with its letter, since
    a box or a gap has to sit where that version's key expects it.

    Returns ({version letter: {row: crop}}, log lines).
    """
    output_path.mkdir(parents=True, exist_ok=True)
    rows, runs, log = {}, {}, []
    for v in versions:
        n, written = answer_rows(v)
        try:
            cols = sheet_columns(v)
        except sheet_layout.RunsError as exc:
            log.append(f'    WARNING: no answer sheet drawn: {exc}')
            return {}, log
        rows[v.version_letter] = (n, tuple(written))
        runs[v.version_letter] = sheet_layout.format_columns(cols) if cols else ''
    shared = len(set((rows[k], runs[k]) for k in rows)) == 1
    crops = {}
    groups = ([(None, versions)] if shared
              else [(v.version_letter, [v]) for v in versions])
    for letter, group in groups:
        first = group[0].version_letter
        n, written = rows[first]
        cols = sheet_layout.parse_columns(runs[first]) if runs[first] else None
        title = safe_name(group[0].title)
        name = (f'{title}_v{letter}_answer_sheet.pdf' if letter
                else f'{title}_answer_sheet.pdf')
        try:
            res = answer_sheet.build_sheet(n, written, heading, version_letter=letter or '',
                                           columns=cols)
        except answer_sheet.SheetError as exc:
            log.append(f'    WARNING: no answer sheet drawn: {exc}')
            continue
        (output_path / name).write_bytes(res.pdf)
        for v in group:
            crops[v.version_letter] = res.boxes
        notes = ([f'{len(written)} written-answer box(es)'] if written else []) + (
            ["rows grouped by question; scan it with this exam's key file"] if cols else [])
        log.append(f'    Sheet → {name}' + (f' ({"; ".join(notes)})' if notes else ''))
    if not shared and (any(w for _, w in rows.values()) or any(runs.values())):
        log.append('    Written or grouped questions fall in different rows in each version, so '
                   'each version has its own answer sheet; hand each out with its exam. Turn on '
                   '"Use same questions across all versions" to get one sheet for all.')
    return crops, log


def parse_question_list(text: str) -> list[int]:
    '''"14, 15 20" -> [14, 15, 20]; raises ValueError naming a bad entry.'''
    out = []
    for tok in text.replace(',', ' ').split():
        if not tok.isdigit():
            raise ValueError(f'"{tok}" is not a question number.')
        out.append(int(tok))
    return out


def validate_build_fields(*, title: str, output_folder: str, mode: str,
                           exact_path: str, pool_rows: list[dict],
                           reprint: bool = False) -> str | None:
    """mode: 'exact' or 'pools'. pool_rows: [{'filepath': str,
    'count_text': str, 'points_text': str}, ...], only consulted when
    mode == 'pools'. reprint: printing an exam saved in a config, whose
    questions are in the config itself, so no source file is checked.

    Returns the first validation failure, matching pyExamPaper's exact
    wording and checking order, or None if everything passes. Touches the
    filesystem only via Path.exists().
    """
    if not title.strip():
        return "Please enter an exam title."
    if not output_folder.strip():
        return "Please select an output folder."
    if reprint:
        return None

    if mode == 'exact':
        if not exact_path.strip():
            return "Please select a question file."
        if not Path(exact_path).exists():
            return f"File not found:\n{exact_path}"
        return None

    # Pool mode: check every row's Pts/Q text first, stop at the first bad one.
    for idx, row in enumerate(pool_rows):
        pts_text = (row.get('points_text', '') or '').strip()
        if pts_text:
            try:
                float(pts_text)
            except ValueError:
                filepath = row.get('filepath', '')
                name = Path(filepath).name if filepath else f'row {idx + 1}'
                return (f'Invalid Pts/Q value "{pts_text}" for:\n{name}\n\n'
                        f'Enter a number or leave blank to use the global default.')

    if not pool_rows:
        return "Please add at least one pool file."

    for row in pool_rows:
        filepath = row.get('filepath', '')
        if not Path(filepath).exists():
            return f"Pool file not found:\n{filepath}"
        try:
            count = int(row.get('count_text', '') or '0')
        except ValueError:
            count = 10
        if count < 1:
            return f"Question count must be ≥ 1 for:\n{Path(filepath).name}"

    return None


def build_config_from_fields(*, title: str, course: str, num_versions: int,
                              shuffle_questions: bool, shuffle_answers: bool,
                              mode: str, exact_path: str, pool_rows: list[dict],
                              version_question: bool, version_question_position: str,
                              default_points: float, same_questions: bool,
                              font_size: str = 'medium') -> BuildConfig:
    """Mirrors ExamCreatorWindow._collect_config's field construction,
    including its blank-title-becomes-'Untitled' fallback (harmless when
    called from the generate path, where title is already validated
    non-blank; needed for the save-config path, which has no validation)."""
    kwargs = dict(
        title=title.strip() or 'Untitled',
        course=course.strip(),
        num_versions=num_versions,
        shuffle_questions=shuffle_questions,
        shuffle_answers=shuffle_answers,
        version_question=version_question,
        version_question_position=version_question_position,
        default_points=default_points,
        same_questions=same_questions,
        font_size=font_size,
    )
    if mode == 'exact':
        kwargs['exact_file'] = Path(exact_path) if exact_path.strip() else None
        kwargs['pools'] = []
    else:
        pools = []
        for row in pool_rows:
            try:
                count = int(row.get('count_text', '') or '0')
            except ValueError:
                count = 10
            pts_text = (row.get('points_text', '') or '').strip()
            if pts_text:
                try:
                    points = float(pts_text)
                except ValueError:
                    points = None
            else:
                points = None
            pools.append(PoolConfig(filepath=Path(row['filepath']), count=count, points=points))
        kwargs['pools'] = pools
        kwargs['exact_file'] = None
    return BuildConfig(**kwargs)


# ---------------------------------------------------------------------------
# Widget class
# ---------------------------------------------------------------------------

def open_sheet_dialog(parent, log_fn):
    '''A standard answer sheet for an exam made elsewhere. Generate Exam
    writes its own sheet, so this is only for exams not built here; it lives
    on the Standard Sheet tab.'''
    win = ctk.CTkToplevel(parent)
    win.title('Make Answer Sheet')
    win.transient(parent.winfo_toplevel())
    win.grab_set()
    pad = {'padx': 12, 'pady': 4, 'sticky': 'w'}

    ctk.CTkLabel(win, text='Number of questions:').grid(row=0, column=0, **pad)
    n_entry = ctk.CTkEntry(win, width=80)
    n_entry.insert(0, '50')
    n_entry.grid(row=0, column=1, **pad)

    ctk.CTkLabel(win, text='Written-answer questions:').grid(row=1, column=0, **pad)
    w_entry = ctk.CTkEntry(win, width=200, placeholder_text='e.g. 14, 15')
    w_entry.grid(row=1, column=1, **pad)
    ctk.CTkLabel(win, text='Each gets a numbered writing box in place of its bubbles. '
                           'Needs 90 or fewer questions.',
                 font=ctk.CTkFont(size=11), text_color='gray').grid(
        row=2, column=0, columnspan=2, padx=12, sticky='w')

    ctk.CTkLabel(win, text='Heading (optional):').grid(row=3, column=0, **pad)
    h_entry = ctk.CTkEntry(win, width=260, placeholder_text='e.g. BIOL 206 Exam 2')
    h_entry.grid(row=3, column=1, **pad)

    logo_var = ctk.BooleanVar(value=True)
    ctk.CTkCheckBox(win, text='Logo (set in Sheet settings)', variable=logo_var).grid(
        row=4, column=0, columnspan=2, **pad)

    def save():
        try:
            n = int(n_entry.get())
            written = parse_question_list(w_entry.get())
            res = answer_sheet.build_sheet(
                n, written, h_entry.get().strip(),
                logo=answer_sheet.SCHOOL_LOGO if logo_var.get() else None)
        except ValueError as exc:     # SheetError is a ValueError
            messagebox.showerror('Make Answer Sheet', str(exc), parent=win)
            return
        path = filedialog.asksaveasfilename(
            parent=win, title='Save answer sheet', defaultextension='.pdf',
            initialfile=f'answer_sheet_{n}q.pdf', filetypes=[('PDF', '*.pdf')])
        if not path:
            return
        Path(path).write_bytes(res.pdf)
        log_fn(f'Answer sheet → {path}')
        if written:
            log_fn('  In Scan Exams, list these as questions to ignore: '
                        + ', '.join(map(str, written)) + '. Draw each answer box when '
                        'the scan asks, or build the exam here to have them placed for you.')
        win.destroy()

    ctk.CTkButton(win, text='Save PDF…', command=save).grid(
        row=5, column=0, columnspan=2, pady=(8, 12))


def ask_new_exam(parent, practical: bool = False):
    """Ask for a title and a location, then make the exam folder with
    exam_folder.create. Returns (exam folder, starter file), or None."""
    what = 'practical' if practical else 'exam'
    title = ctk.CTkInputDialog(title=f'New {what}',
                               text=f'Title of the {what} (it names the folder):').get_input()
    if not title or not title.strip():
        return None
    here = exam_folder.current()
    location = filedialog.askdirectory(
        parent=parent, title=f'Choose where to make the {what} folder',
        initialdir=str(here.parent) if here else None)
    if not location:
        return None
    try:
        made = exam_folder.create(location, title, practical=practical)
    except (ValueError, OSError) as exc:
        messagebox.showerror(f'New {what}', str(exc), parent=parent)
        return None
    exam_folder.set_current(made[0])
    return made


def open_in_editor(path: Path):
    """Open a starter file in the system's editor for its type."""
    import os
    import subprocess
    import sys
    try:
        if sys.platform == 'darwin':
            subprocess.run(['open', '-t', str(path)], check=False)
        elif sys.platform == 'win32':
            os.startfile(str(path))  # noqa: S606 (a file the app just wrote)
        else:
            subprocess.run(['xdg-open', str(path)], check=False)
    except OSError:
        pass


def tidy_exam_folder(parent, log_fn):
    """Choose an old exam folder, show what tidying it would move, and move
    it on confirmation (exam_folder.plan_tidy and apply_tidy)."""
    folder = filedialog.askdirectory(
        parent=parent, title='Choose an exam folder to tidy',
        initialdir=exam_folder.start_in())
    if not folder:
        return
    try:
        plan = exam_folder.plan_tidy(folder)
    except ValueError as exc:
        messagebox.showerror('Tidy exam folder', str(exc), parent=parent)
        return
    if plan.empty:
        messagebox.showinfo('Tidy exam folder', plan.describe(), parent=parent)
        return
    win = ctk.CTkToplevel(parent)
    win.title('Tidy exam folder')
    win.transient(parent.winfo_toplevel())
    ctk.CTkLabel(win, anchor='w', justify='left', wraplength=640,
                 text='These moves put the folder in the new layout. Nothing is deleted or '
                      'overwritten, and each move is listed in tidy_log.txt.').pack(
        fill='x', padx=12, pady=(12, 6))
    box = ctk.CTkTextbox(win, width=680, height=320, wrap='none')
    box.insert('end', plan.describe())
    box.configure(state='disabled')
    box.pack(fill='both', expand=True, padx=12)
    buttons = ctk.CTkFrame(win, fg_color='transparent')
    buttons.pack(fill='x', padx=12, pady=12)

    def go():
        try:
            skipped = exam_folder.apply_tidy(plan)
        except OSError as exc:
            messagebox.showerror('Tidy exam folder', str(exc), parent=win)
            return
        log_fn(f'Tidied {plan.folder}.')
        for line in skipped:
            log_fn(f'  Skipped: {line}')
        for line in plan.skipped:
            log_fn(f'  Not moved: {line}')
        exam_folder.set_current(plan.folder)
        win.destroy()
    ctk.CTkButton(buttons, text='Tidy', command=go).pack(side='right')
    ctk.CTkButton(buttons, text='Cancel', fg_color='gray40', hover_color='gray30',
                  command=win.destroy).pack(side='right', padx=8)
    win.after(100, win.grab_set)


class BuildExamUI(ctk.CTkFrame):
    """One tab's worth of UI. `log_fn` is pyScanUI's existing shared
    status-log appender (self._log) -- this tab has no log pane of its
    own, matching the house convention of one shared log across tabs."""

    def __init__(self, parent, log_fn):
        super().__init__(parent, fg_color='transparent')
        self.log_fn = log_fn
        self._source_mode = ctk.StringVar(value='exact')
        self._pool_rows: list[dict] = []
        self._saved_versions: list[ExamVersion] = []
        self.pack(fill='both', expand=True)
        self._build_ui()

    # -- layout ------------------------------------------------------------

    def _build_ui(self):
        # The action sits in a footer outside the scrolling settings, so it
        # is always in view.
        footer = ctk.CTkFrame(self, fg_color='transparent')
        footer.pack(side='bottom', fill='x', pady=(6, 0))
        self._build_generate_button(footer)
        content = ctk.CTkScrollableFrame(self, fg_color='transparent')
        content.pack(fill='both', expand=True)

        self._build_header_section(content)
        self._build_source_section(content)
        self._build_options_section(content)
        self._build_output_section(content)
        self._build_config_buttons(content)

        self._on_source_mode_changed()
        self._update_same_questions_visibility()

    def _build_header_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.pack(fill='x', pady=(0, 8))
        ctk.CTkLabel(frame, text='Exam Header', font=ctk.CTkFont(weight='bold')).grid(
            row=0, column=0, columnspan=2, sticky='w', pady=(0, 4))

        ctk.CTkLabel(frame, text='Title:').grid(row=1, column=0, padx=(0, 6), pady=2, sticky='w')
        self.title_entry = ctk.CTkEntry(frame, width=350)
        self.title_entry.insert(0, 'Exam 1')
        self.title_entry.grid(row=1, column=1, pady=2, sticky='w')

        ctk.CTkLabel(frame, text='Course:').grid(row=2, column=0, padx=(0, 6), pady=2, sticky='w')
        self.course_entry = ctk.CTkEntry(frame, width=350)
        self.course_entry.grid(row=2, column=1, pady=2, sticky='w')

    def _build_source_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.pack(fill='x', pady=(0, 8))
        ctk.CTkLabel(frame, text='Question Source', font=ctk.CTkFont(weight='bold')).grid(
            row=0, column=0, columnspan=3, sticky='w', pady=(0, 4))

        radio_row = ctk.CTkFrame(frame, fg_color='transparent')
        radio_row.grid(row=1, column=0, columnspan=3, sticky='w')
        ctk.CTkRadioButton(radio_row, text='Exact File', variable=self._source_mode,
                            value='exact', command=self._on_source_mode_changed).pack(
            side='left', padx=(0, 16))
        ctk.CTkRadioButton(radio_row, text='Question Pools', variable=self._source_mode,
                            value='pools', command=self._on_source_mode_changed).pack(side='left')
        # Outside both source panels: the mode a user is in should not hide it.
        ctk.CTkButton(radio_row, text='Import QTI…', command=self._import_qti).pack(
            side='left', padx=(24, 0))

        self._exact_frame =ctk.CTkFrame(frame, fg_color='transparent')
        self._exact_frame.grid(row=2, column=0, columnspan=3, sticky='w', pady=(6, 0))
        ctk.CTkLabel(self._exact_frame, text='File:').grid(row=0, column=0, padx=(0, 6), sticky='w')
        self.exact_entry = ctk.CTkEntry(self._exact_frame, width=350)
        self.exact_entry.grid(row=0, column=1, sticky='w')
        ctk.CTkButton(self._exact_frame, text='Browse…', width=90,
                       command=self._browse_exact).grid(row=0, column=2, padx=(6, 0), sticky='w')

        self._pool_frame = ctk.CTkFrame(frame, fg_color='transparent')
        self._pool_frame.grid(row=2, column=0, columnspan=3, sticky='ew', pady=(6, 0))
        self._build_pool_section(self._pool_frame)

    def _build_pool_section(self, parent):
        btn_row = ctk.CTkFrame(parent, fg_color='transparent')
        btn_row.pack(fill='x', anchor='w')
        ctk.CTkButton(btn_row, text='Add Pool File…', command=self._add_pool_files).pack(side='left')

        header = ctk.CTkFrame(parent, fg_color='transparent')
        header.pack(fill='x', pady=(6, 0))
        ctk.CTkLabel(header, text='File Path', font=ctk.CTkFont(weight='bold'),
                     width=260, anchor='w').grid(row=0, column=0, sticky='w')
        ctk.CTkLabel(header, text='In Bank', font=ctk.CTkFont(weight='bold'),
                     width=70, anchor='center').grid(row=0, column=1)
        ctk.CTkLabel(header, text='# to pull', font=ctk.CTkFont(weight='bold'),
                     width=70, anchor='center').grid(row=0, column=2)
        ctk.CTkLabel(header, text='Pts/Q', font=ctk.CTkFont(weight='bold'),
                     width=65, anchor='center').grid(row=0, column=3)
        ctk.CTkLabel(header, text='', width=30).grid(row=0, column=4)

        ctk.CTkLabel(parent, text=('Pts/Q: leave blank to use the global default below. '
                                    'A pts: tag in the source file always takes priority.'),
                     font=ctk.CTkFont(size=11), text_color='gray',
                     anchor='w', justify='left', wraplength=520).pack(fill='x', pady=(0, 4))

        self._pool_rows_frame = ctk.CTkFrame(parent, fg_color='transparent')
        self._pool_rows_frame.pack(fill='x')

        self._pool_total_label = ctk.CTkLabel(parent, text='Total: 0 questions — 0.0 pts',
                                               font=ctk.CTkFont(size=11), text_color='gray')
        self._pool_total_label.pack(anchor='w', pady=(4, 0))

    def _build_options_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.pack(fill='x', pady=(0, 8))
        ctk.CTkLabel(frame, text='Options', font=ctk.CTkFont(weight='bold')).grid(
            row=0, column=0, columnspan=2, sticky='w', pady=(0, 4))

        self.shuffle_q_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(frame, text='Shuffle question order', variable=self.shuffle_q_var).grid(
            row=1, column=0, columnspan=2, sticky='w', pady=2)

        self.shuffle_a_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(frame, text='Shuffle answer order', variable=self.shuffle_a_var).grid(
            row=2, column=0, columnspan=2, sticky='w', pady=2)

        ctk.CTkLabel(frame, text='Number of versions:').grid(
            row=3, column=0, padx=(0, 6), pady=2, sticky='w')
        self.num_versions_entry = ctk.CTkEntry(frame, width=60)
        self.num_versions_entry.insert(0, '1')
        self.num_versions_entry.grid(row=3, column=1, pady=2, sticky='w')
        self.num_versions_entry.bind('<KeyRelease>', lambda e: self._update_same_questions_visibility())
        ctk.CTkLabel(frame, text=f'(A–{chr(ord("A") + MAX_VERSIONS - 1)}, '
                                 f'the most the answer sheet can encode)',
                     text_color='gray60').grid(
            row=3, column=2, padx=(6, 0), pady=2, sticky='w')

        ctk.CTkLabel(frame, text='Default pts/question:').grid(
            row=4, column=0, padx=(0, 6), pady=2, sticky='w')
        self.default_pts_entry = ctk.CTkEntry(frame, width=60)
        self.default_pts_entry.insert(0, '1.0')
        self.default_pts_entry.grid(row=4, column=1, pady=2, sticky='w')
        self.default_pts_entry.bind('<KeyRelease>', lambda e: self._update_pool_totals())

        self._same_q_frame = ctk.CTkFrame(frame, fg_color='transparent')
        self._same_q_frame.grid(row=5, column=0, columnspan=2, sticky='w', pady=2)
        self.same_questions_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            self._same_q_frame,
            text='Use same questions across all versions (shuffle by default)',
            variable=self.same_questions_var, command=self._on_same_questions_toggled,
        ).pack(anchor='w')

        self.version_q_var = ctk.BooleanVar(value=False)
        vq_row = ctk.CTkFrame(frame, fg_color='transparent')
        vq_row.grid(row=6, column=0, columnspan=2, sticky='w', pady=2)
        ctk.CTkCheckBox(vq_row, text='Add version identifier question', variable=self.version_q_var,
                         command=self._on_version_q_toggled).pack(side='left')
        self.version_pos_menu = ctk.CTkOptionMenu(vq_row, values=list(VERSION_POSITION_LABELS.keys()),
                                                    width=140, state='disabled')
        self.version_pos_menu.pack(side='left', padx=(8, 0))

        font_row = ctk.CTkFrame(frame, fg_color='transparent')
        font_row.grid(row=7, column=0, columnspan=3, sticky='w', pady=2)
        ctk.CTkLabel(font_row, text='Font size:').pack(side='left', padx=(0, 6))
        self.font_size_menu = ctk.CTkOptionMenu(font_row, values=list(FONT_SIZES), width=110)
        self.font_size_menu.set('medium')
        self.font_size_menu.pack(side='left')

    def _build_output_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.pack(fill='x', pady=(0, 4))
        ctk.CTkLabel(frame, text='Output folder:').grid(row=0, column=0, padx=(0, 6), sticky='w')
        self.output_entry = ctk.CTkEntry(frame, width=350)
        self.output_entry.grid(row=0, column=1, sticky='w')
        ctk.CTkButton(frame, text='Browse…', width=90, command=self._browse_output).grid(
            row=0, column=2, padx=(6, 0), sticky='w')

    def _build_config_buttons(self, parent):
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.pack(fill='x', pady=(0, 4), anchor='w')
        ctk.CTkButton(frame, text='New exam…', command=self._new_exam).grid(
            row=0, column=0, padx=(0, 8), sticky='w')
        ctk.CTkButton(frame, text='Load Config…', command=self._load_config_file).grid(
            row=0, column=1, padx=(0, 8), sticky='w')
        ctk.CTkButton(frame, text='Save Config…', command=self._save_config_file).grid(
            row=0, column=2, sticky='w')
        ctk.CTkButton(frame, text='Tidy exam folder…', fg_color='gray40', hover_color='gray30',
                      command=lambda: tidy_exam_folder(self, self.log_fn)).grid(
            row=0, column=3, padx=(8, 0), sticky='w')

        self.reprint_var = ctk.BooleanVar(value=False)
        self._reprint_check = ctk.CTkCheckBox(
            frame, text='Reprint the saved exam (same questions, order, and answer keys)',
            variable=self.reprint_var)
        self._reprint_check.grid(row=1, column=0, columnspan=4, sticky='w', pady=(6, 0))
        self._reprint_check.grid_remove()

    def _build_generate_button(self, parent):
        ctk.CTkButton(parent, text='Generate Exam', height=40, width=220,
                      font=ctk.CTkFont(size=15, weight='bold'),
                      fg_color='#2563eb', hover_color='#1d4ed8',
                      command=self._on_generate).pack(side='right', padx=10)

    # -- source-mode / conditional-row wiring -------------------------------

    def _on_source_mode_changed(self):
        if self._source_mode.get() == 'exact':
            self._exact_frame.grid()
            self._pool_frame.grid_remove()
        else:
            self._pool_frame.grid()
            self._exact_frame.grid_remove()
        self._update_same_questions_visibility()

    def _update_same_questions_visibility(self):
        try:
            num_versions = int(self.num_versions_entry.get() or '1')
        except ValueError:
            num_versions = 1
        if num_versions > 1 and self._source_mode.get() == 'pools':
            self._same_q_frame.grid()
        else:
            self._same_q_frame.grid_remove()
            self.same_questions_var.set(False)

    def _on_same_questions_toggled(self):
        if self.same_questions_var.get():
            self.shuffle_q_var.set(True)
            self.shuffle_a_var.set(True)

    def _on_version_q_toggled(self):
        self.version_pos_menu.configure(state='normal' if self.version_q_var.get() else 'disabled')

    # -- pool rows -----------------------------------------------------------

    @staticmethod
    def _elide_left(path: str, max_chars: int = 42) -> str:
        if len(path) <= max_chars:
            return path
        return '…' + path[-(max_chars - 1):]

    def _add_pool_row(self, filepath: str, count=10, points_str='') -> dict:
        row_frame = ctk.CTkFrame(self._pool_rows_frame, fg_color='transparent')
        row_frame.pack(fill='x', pady=1)

        path_label = ctk.CTkLabel(row_frame, text=self._elide_left(filepath), width=260, anchor='w')
        path_label.grid(row=0, column=0, sticky='w')
        in_bank_label = ctk.CTkLabel(row_frame, text='…', width=70, anchor='center')
        in_bank_label.grid(row=0, column=1)
        count_entry = ctk.CTkEntry(row_frame, width=70, justify='center')
        count_entry.insert(0, str(count))
        count_entry.grid(row=0, column=2, padx=2)
        points_entry = ctk.CTkEntry(row_frame, width=65, justify='center')
        points_entry.insert(0, points_str)
        points_entry.grid(row=0, column=3, padx=2)
        remove_btn = ctk.CTkButton(row_frame, text='✕', width=30,
                                    fg_color='gray40', hover_color='gray30')
        remove_btn.grid(row=0, column=4, padx=(4, 0))

        row = {'frame': row_frame, 'filepath': filepath, 'in_bank_label': in_bank_label,
               'count_entry': count_entry, 'points_entry': points_entry}
        remove_btn.configure(command=lambda: self._remove_pool_row(row))
        count_entry.bind('<KeyRelease>', lambda e: self._update_pool_totals())
        points_entry.bind('<KeyRelease>', lambda e: self._update_pool_totals())

        self._pool_rows.append(row)
        self._update_pool_totals()
        return row

    def _remove_pool_row(self, row: dict):
        row['frame'].destroy()
        self._pool_rows.remove(row)
        self._update_pool_totals()

    def _add_pool_files(self):
        last_pool = self._pool_rows[-1]['filepath'] if self._pool_rows else ''
        paths = filedialog.askopenfilenames(
            title='Select pool file(s)',
            initialdir=self._existing_dir(last_pool) or self._output_dir() or None,
            filetypes=[('Text/Markdown files', '*.txt *.md'), ('All files', '*.*')])
        if not paths:
            return
        if not self.output_entry.get().strip():
            self.output_entry.insert(0, str(Path(paths[0]).parent))
        for path in paths:
            row = self._add_pool_row(path, count=10, points_str='')
            try:
                qs, warnings = parse_file(Path(path))
                n = len(qs)
                row['in_bank_label'].configure(text=str(n))
                if n < 10:
                    row['count_entry'].delete(0, 'end')
                    row['count_entry'].insert(0, str(n))
            except Exception:
                row['in_bank_label'].configure(text='0')
        self._update_pool_totals()

    def _import_qti(self):
        """Convert a Canvas QTI export into a bank file and add it as a pool.

        The conversion is lossy in one direction only: question types the
        answer sheet cannot hold are dropped, and every drop is named in the
        log rather than passed over quietly, so the pool count in the row can
        be reconciled against the quiz it came from.
        """
        zip_path = filedialog.askopenfilename(
            title='Select a Canvas QTI export (.zip)',
            initialdir=self._output_dir() or None,
            filetypes=[('QTI export', '*.zip'), ('All files', '*.*')])
        if not zip_path:
            return
        titles = peek_titles(Path(zip_path))
        suggested = f'{safe_name(titles[0])}.txt' if titles else f'{Path(zip_path).stem}.txt'
        out_path = filedialog.asksaveasfilename(
            title='Save converted question bank as',
            initialfile=suggested,
            initialdir=self._output_dir() or str(Path(zip_path).parent),
            defaultextension='.txt',
            filetypes=[('Text files', '*.txt'), ('Markdown files', '*.md'),
                       ('All files', '*.*')])
        if not out_path:
            return
        try:
            result = convert_qti_zip(Path(zip_path), Path(out_path))
        except Exception as exc:
            self.log_fn(f'Could not convert {Path(zip_path).name}:\n{exc}')
            return

        self.log_fn(f'Converted {Path(zip_path).name} → {Path(out_path).name}: '
                    f'{summarize(result)}')
        for warning in result.warnings:
            self.log_fn(f'  WARNING: {warning}')
        if result.images:
            self.log_fn(f'  {len(result.images)} image(s) saved to '
                        f'{Path(out_path).stem}_images/')
        if not result.total:
            self.log_fn('  Nothing converted, so no pool was added.')
            return
        self.log_fn('  Check the converted file before building: Canvas question '
                    'text is HTML, and this flattens it to plain text.')

        questions, warnings = parse_file(Path(out_path))
        for warning in warnings:
            self.log_fn(f'  WARNING: {warning}')
        row = self._add_pool_row(out_path, count=10, points_str='')
        row['in_bank_label'].configure(text=str(len(questions)))
        if len(questions) < 10:
            row['count_entry'].delete(0, 'end')
            row['count_entry'].insert(0, str(len(questions)))
        if not self.output_entry.get().strip():
            self.output_entry.insert(0, str(Path(out_path).parent))
        self._update_pool_totals()
        # The import can start from Exact File, where the new row would be hidden.
        self._source_mode.set('pools')
        self._on_source_mode_changed()

    def _collect_pool_row_data(self) -> list[dict]:
        return [{'filepath': r['filepath'], 'count_text': r['count_entry'].get(),
                  'points_text': r['points_entry'].get()} for r in self._pool_rows]

    def _parse_default_points(self) -> float:
        try:
            return float(self.default_pts_entry.get())
        except ValueError:
            return 1.0

    def _update_pool_totals(self):
        rows = [{'count_text': r['count_entry'].get(), 'points_text': r['points_entry'].get()}
                for r in self._pool_rows]
        count, pts = compute_pool_totals(rows, self._parse_default_points())
        self._pool_total_label.configure(text=f'Total: {count} questions — {pts:.1f} pts')

    # -- file pickers ---------------------------------------------------------

    def _browse_exact(self):
        path = filedialog.askopenfilename(
            title='Select question file',
            initialdir=(self._existing_dir(self.exact_entry.get())
                        or self._output_dir() or None),
            filetypes=[('Text/Markdown files', '*.txt *.md'), ('All files', '*.*')])
        if not path:
            return
        self.exact_entry.delete(0, 'end')
        self.exact_entry.insert(0, path)
        if not self.output_entry.get().strip():
            self.output_entry.insert(0, str(Path(path).parent))

    def _existing_dir(self, text: str) -> str:
        """Nearest existing directory at or above `text`, or '' if there is none."""
        text = text.strip()
        if not text:
            return ''
        candidate = Path(text).expanduser()
        for path in (candidate, *candidate.parents):
            if path.is_dir():
                return str(path)
        return ''

    def _output_dir(self) -> str:
        return self._existing_dir(self.output_entry.get())

    def _browse_output(self):
        path = filedialog.askdirectory(
            title='Select output folder',
            initialdir=self._output_dir() or None)
        if not path:
            return
        self.output_entry.delete(0, 'end')
        self.output_entry.insert(0, path)

    # -- generate ---------------------------------------------------------------

    @staticmethod
    def _safe_int(text: str, default: int) -> int:
        try:
            return int(text or default)
        except ValueError:
            return default

    def _on_generate(self):
        title = self.title_entry.get()
        output_folder = self.output_entry.get().strip()
        mode = self._source_mode.get()
        exact_path = self.exact_entry.get()
        pool_rows = self._collect_pool_row_data()
        reprint = self.reprint_var.get() and bool(self._saved_versions)

        error = validate_build_fields(title=title, output_folder=output_folder, mode=mode,
                                       exact_path=exact_path, pool_rows=pool_rows,
                                       reprint=reprint)
        if error:
            self.log_fn(error)
            return

        requested_versions = max(1, self._safe_int(self.num_versions_entry.get(), 1))
        num_versions = min(MAX_VERSIONS, requested_versions)
        if requested_versions > num_versions:
            self.log_fn(f'Note: {requested_versions} versions requested, but the answer sheet '
                        f'only encodes {MAX_VERSIONS} (A–{chr(ord("A") + MAX_VERSIONS - 1)}). '
                        f'Building {num_versions}.')
        default_points = self._parse_default_points()
        version_position = VERSION_POSITION_LABELS.get(self.version_pos_menu.get(), 'last')

        config = build_config_from_fields(
            title=title, course=self.course_entry.get(), num_versions=num_versions,
            shuffle_questions=self.shuffle_q_var.get(), shuffle_answers=self.shuffle_a_var.get(),
            mode=mode, exact_path=exact_path, pool_rows=pool_rows,
            version_question=self.version_q_var.get(), version_question_position=version_position,
            default_points=default_points, same_questions=self.same_questions_var.get(),
            font_size=self.font_size_menu.get(),
        )
        # Each build gets its own folder, so its images/ can never be a bank's own
        # images/ folder. The config still records the parent, which is the field.
        # A source written for this exam (in an exam folder's 0-source/)
        # builds into that exam folder; a shared bank builds into
        # <output folder>/<title>/
        source = config.exact_file if not config.pools else None
        output_path = build_folder(output_folder, config.title, source)
        # Decided before an old build is deleted, since its files are what
        # mark an exam folder as built flat
        print_path, keys_path = stage_dirs(output_folder, config.title, source)
        if not reprint and config_file(output_folder, config.title, source).exists():
            if not messagebox.askyesno(
                    'Replace existing exam?',
                    f"An exam titled '{config.title}' was already built in\n{output_path}\n\n"
                    f"Building again draws new questions and new answer keys, and deletes "
                    f"the old exam files and keys. If that exam has been handed out, "
                    f"click No and give this one a new title.\n\nReplace it?",
                    icon='warning', default='no', parent=self):
                self.log_fn('Build cancelled; the existing exam was left as it is.')
                return
            for old in previous_build_files(output_folder, config.title, source):
                old.unlink()
            self.log_fn(f'Deleted the previous build of {config.title}.')

        try:
            renderer = ExamRenderer()
            if reprint:
                self.log_fn('Reprinting the exam saved in the config; source files, counts, '
                            'and shuffle settings are not used.')
                versions = [dataclasses.replace(v, title=config.title, course=config.course)
                            for v in self._saved_versions]
                config.num_versions = len(versions)
            else:
                self.log_fn('Parsing question sources…')
                versions, warnings = ExamBuilder().build(config)
                for w in warnings:
                    self.log_fn(f'  WARNING: {w}')
            self.log_fn(f'Building {len(versions)} version(s)…')
            total_versions = len(versions)
            heading = ' '.join(s for s in (config.course.strip(), config.title.strip()) if s)
            sheet_crops, sheet_log = write_answer_sheets(versions, print_path, heading)
            for line in sheet_log:
                self.log_fn(line)
            html_paths = []
            for version in versions:
                v_letter = version.version_letter
                slots = sum(slot_count(q) for q in version.questions)
                # The slot count, not the question count, is what has to fit
                # the paper -- OR/MT/MD each take several slots.
                sheet_note = ('' if answer_sheet_for(slots)
                              else ' — TOO LARGE for the answer sheet')
                self.log_fn(f'\n  Version {v_letter} ({len(version.questions)} questions, '
                            f'{slots} answer-sheet rows{sheet_note})')
                html_path, html_warnings = renderer.to_html(version, print_path, total_versions,
                                                            config.default_points, config.font_size)
                self.log_fn(f'    HTML  → {html_path.name}')
                for w in html_warnings:
                    self.log_fn(f'      WARNING: {w}')
                md_path = renderer.to_markdown(version, print_path)
                self.log_fn(f'    MD    → {md_path.name}')
                key_name = f'{safe_name(version.title)}_v{v_letter}_key.csv'
                keys_path.mkdir(parents=True, exist_ok=True)
                key_path = keys_path / key_name
                save_key(version, key_path, config.default_points,
                         open_coords=sheet_crops.get(v_letter))
                self.log_fn(f'    Key   → {key_path.name}')
                html_paths.append(html_path)

            self.log_fn('\nPrinting the exam to PDF…')
            pdfs, pdf_warnings = browser_pdf.print_all(html_paths)
            for pdf in pdfs:
                self.log_fn(f'    PDF   → {pdf.name}')
            for w in pdf_warnings:
                self.log_fn(f'    WARNING: {w}')

            # The config records the exam as printed, which is the only way to
            # reprint it later with the same keys, so a failed save is logged.
            config_path = config_file(output_folder, config.title, source)
            try:
                save_config(config, Path(output_folder), config_path, versions)
                self.log_fn(f'    Config → {config_path.name}')
            except Exception as exc:
                self.log_fn(f'    WARNING: config not saved, so this exam cannot be '
                            f'reprinted from it: {exc}')
            self._set_saved_versions(versions, reprint=reprint)

            self.log_fn('\nDone.')
            self.log_fn(f'\nOutput saved to: {output_path}')
            if print_path != output_path:
                (output_path / exam_folder.SCANS).mkdir(exist_ok=True)
                self.log_fn(f'Print from {exam_folder.PRINT}/. After the exam, scan the stack '
                            f'into {output_path.name}/{exam_folder.SCANS}/, and load the keys '
                            f'from {exam_folder.KEYS}/ on the Scan tab.')
            exam_folder.set_current(output_path)
        except Exception:
            self.log_fn(f'\nERROR:\n{traceback.format_exc()}')

    # -- config load/save ---------------------------------------------------

    def _load_config_file(self):
        # macOS Tk crashes on multi-dot patterns like *.exam.json, so match on
        # the real extension instead.
        path = filedialog.askopenfilename(
            title='Load Exam Config',
            initialdir=self._output_dir() or exam_folder.start_in(),
            filetypes=[('Exam config files', '*.json'), ('All files', '*.*')])
        if not path:
            return
        try:
            config, output_folder = load_config(Path(path))
            self._populate_from_config(config, output_folder)
            self._set_saved_versions(load_versions(Path(path)), reprint=True)
            exam_folder.set_current(path)
        except Exception as exc:
            self.log_fn(f'Could not load config:\n{exc}')

    def _new_exam(self):
        """Make an exam folder with a starter bank, and fill the tab in to build it."""
        made = ask_new_exam(self)
        if not made:
            return
        exam, bank = made
        config, output_folder = load_config(exam / f'{exam.name}.exam.json')
        self._populate_from_config(config, output_folder)
        self._set_saved_versions([], reprint=False)
        self.log_fn(f'Made {exam} with its stage folders. Write the questions in '
                    f'{bank.name} (it is open in your editor), then click Generate Exam.')
        open_in_editor(bank)

    def _save_config_file(self):
        title = self.title_entry.get().strip() or 'exam'
        suggested = f'{safe_name(title)}.exam.json'
        path = filedialog.asksaveasfilename(
            title='Save Exam Config', initialfile=suggested,
            initialdir=self._output_dir() or None,
            defaultextension='.json',
            filetypes=[('Exam config files', '*.json'), ('All files', '*.*')])
        if not path:
            return
        dest = Path(path)
        if dest.suffix != '.json':
            dest = dest.with_suffix('.exam.json')
        try:
            config = build_config_from_fields(
                title=self.title_entry.get(), course=self.course_entry.get(),
                num_versions=max(1, min(MAX_VERSIONS,
                                        self._safe_int(self.num_versions_entry.get(), 1))),
                shuffle_questions=self.shuffle_q_var.get(), shuffle_answers=self.shuffle_a_var.get(),
                mode=self._source_mode.get(), exact_path=self.exact_entry.get(),
                pool_rows=self._collect_pool_row_data(),
                version_question=self.version_q_var.get(),
                version_question_position=VERSION_POSITION_LABELS.get(
                    self.version_pos_menu.get(), 'last'),
                default_points=self._parse_default_points(),
                same_questions=self.same_questions_var.get(),
                font_size=self.font_size_menu.get(),
            )
            output_folder = Path(self.output_entry.get().strip() or '.')
            save_config(config, output_folder, dest,
                        self._saved_versions if self.reprint_var.get() else None)
        except Exception as exc:
            self.log_fn(f'Could not save config:\n{exc}')

    def _set_saved_versions(self, versions: list[ExamVersion], reprint: bool):
        """Remember an exam that can be reprinted, and show the reprint box.

        A loaded config's exam starts checked, since reprinting is why the
        config was loaded. An exam just built starts unchecked, so clicking
        Generate again still draws a fresh sample, as it always has.
        """
        self._saved_versions = versions
        self.reprint_var.set(reprint and bool(versions))
        if versions:
            self._reprint_check.grid()
        else:
            self._reprint_check.grid_remove()

    def _populate_from_config(self, config: BuildConfig, output_folder: Path):
        self.title_entry.delete(0, 'end')
        self.title_entry.insert(0, config.title)
        self.course_entry.delete(0, 'end')
        self.course_entry.insert(0, config.course)
        self.num_versions_entry.delete(0, 'end')
        self.num_versions_entry.insert(0, str(config.num_versions))
        self.shuffle_q_var.set(config.shuffle_questions)
        self.shuffle_a_var.set(config.shuffle_answers)
        self.version_q_var.set(config.version_question)
        self._on_version_q_toggled()
        self.version_pos_menu.set(
            VERSION_POSITION_VALUES.get(config.version_question_position, 'at end of exam'))
        self.default_pts_entry.delete(0, 'end')
        self.default_pts_entry.insert(0, str(config.default_points))
        self.font_size_menu.set(config.font_size)

        out_str = str(output_folder) if str(output_folder) not in ('', '.') else ''
        self.output_entry.delete(0, 'end')
        self.output_entry.insert(0, out_str)

        for row in list(self._pool_rows):
            self._remove_pool_row(row)
        self.exact_entry.delete(0, 'end')

        if config.exact_file:
            self._source_mode.set('exact')
            self.exact_entry.insert(0, str(config.exact_file))
        else:
            self._source_mode.set('pools')
            for pool in config.pools:
                pts_str = str(pool.points) if pool.points is not None else ''
                row = self._add_pool_row(str(pool.filepath), count=pool.count, points_str=pts_str)
                try:
                    qs, warnings = parse_file(pool.filepath)
                    row['in_bank_label'].configure(text=str(len(qs)))
                except Exception:
                    row['in_bank_label'].configure(text='0')
        self._on_source_mode_changed()

        # Set same_questions last -- its visibility depends on versions and
        # source mode already being set (see _update_same_questions_visibility).
        self.same_questions_var.set(config.same_questions)
