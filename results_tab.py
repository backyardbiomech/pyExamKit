"""
results_tab.py

The Results tab: a scan's results with their edits applied, as summary
statistics and a grade chart, a table of questions, and a table of students,
and the place to make those edits: adjustments, key changes and credit for a
question, the answers a written question accepts, one student's points on
one question, an answer the scanner misread. Review lists the scan's alerts
beside the part of the sheet each is about (alerts.py). Each edit is saved to
app_data/edits.json as it is made; Export rewrites the gradebook and Canvas
file. A scan opens the tab on its own outputs folder when it finishes;
Choose… opens any earlier one. docs/dev/results-tab.md has the design, and
results_model.py the numbers and the edits.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk

import alerts
import analysis
import charts
import exam_folder
import outputs
import results_model as rm

VIEWS = ('Summary', 'Questions', 'Written', 'Students', 'Review', 'Edits')
FILLER = '_filler'                                      # the column that takes a table's slack
FLAG_FILL = {'Light': '#F8CBAD', 'Dark': '#6B3A2A'}     # the gradebook's flag color, and a dark one
PENDING_COLOR = ('#B35C00', '#E8A33D')                  # edits not yet exported
ERROR_COLOR = ('#C0392B', '#FF7B6B')
WRITTEN_HINT = ('Select a question to see what students wrote and what the key accepts. A new '
                'answer upgrades everyone whose reading is exactly it; removing one takes the credit '
                'back from them.')
REVIEW_HINT = ('Select an alert to see that part of the sheet. Set the answer you see, and the '
               'points follow from it, or mark it read correctly.')
MARK_COLOR = (220, 40, 40)
SHOWN_WIDTH = 360                                       # the sheet image on the Review view
SHOWN_HEIGHT = (150, 330)                               # at most: close up, whole page


def _fmt(x, digits: int = 2) -> str:
    if x is None:
        return ''
    x = round(float(x), digits)
    return f'{int(x)}' if x.is_integer() else f'{x:g}'


def _one_line(text, limit: int = 110) -> str:
    """Text as a single line for a table cell, cut where it runs past what a
    column can plausibly show; the whole of it is in the view below."""
    text = ' '.join(str(text or '').split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def _who(s) -> tuple:
    """Which student a row is, for keeping the selection across an edit. Not
    their version and row, which both change when their version does: their
    name and ID, and the row only for two students read as the same person."""
    return (s.name, s.student_id, '' if s.student_id else s.row)


def _number(text: str, what: str = 'Points') -> float:
    try:
        return float(text.strip() or 0)
    except ValueError:
        raise ValueError(f'{what} must be a number.') from None


def _with_pct(x, possible) -> str:
    if x is None:
        return ''
    return f'{_fmt(x)} ({x / possible:.1%})' if possible else _fmt(x)


def open_file(path: Path) -> None:
    """Open a file in the system's own viewer."""
    if sys.platform == 'darwin':
        subprocess.run(['open', str(path)], check=False)
    elif sys.platform == 'win32':
        os.startfile(str(path))  # noqa: S606 (a marked sheet the app wrote)
    else:
        subprocess.run(['xdg-open', str(path)], check=False)


class ResultsUI(ctk.CTkFrame):
    def __init__(self, parent, log_fn):
        super().__init__(parent, fg_color='transparent')
        self.log_fn = log_fn
        self.res: rm.Results | None = None
        self._build_ui()

    # ── Layout ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        bold = ctk.CTkFont(weight='bold')
        header = ctk.CTkFrame(self, fg_color='transparent')
        header.pack(fill='x')
        ctk.CTkLabel(header, text='Results folder', font=bold).pack(side='left')
        self.folder_entry = ctk.CTkEntry(header, width=420)
        self.folder_entry.pack(side='left', padx=(8, 0), fill='x', expand=True)
        self.folder_entry.bind('<Return>', lambda e: self.open(self.folder_entry.get().strip()))
        ctk.CTkButton(header, text='Choose…', width=90, command=self._choose).pack(
            side='left', padx=(6, 0))
        # Shown when the exam has more than one scan (a makeup beside the main
        # stack): each scan keeps its own results, one click apart
        self.scan_menu = ctk.CTkOptionMenu(header, values=[''], width=150,
                                           command=self._switch_scan)
        self._scan_paths: dict[str, Path] = {}
        self.export_button = ctk.CTkButton(header, text='Export', width=90, state='disabled',
                                           command=self._export)
        self.export_button.pack(side='left', padx=(6, 0))
        self.status = ctk.CTkLabel(self, text='Scan exams, or choose the exam folder (or '
                                              'results folder) of an earlier scan.',
                                   anchor='w', justify='left', text_color='gray',
                                   font=ctk.CTkFont(size=12))
        self.status.pack(fill='x', pady=(4, 0))
        # Whether the gradebook and Canvas file carry the edits, and what the
        # last action did
        self.notice = ctk.CTkLabel(self, text='', anchor='w', justify='left',
                                   font=ctk.CTkFont(size=12))
        self.notice.pack(fill='x', pady=(0, 4))
        # Wrap to the tab's width, not the label's own: a label that sets its
        # wrap from its own size resizes itself, and so on without end
        def wrap(e):
            for label in (self.status, self.notice):
                label.configure(wraplength=max(e.width - 8, 200))
        self.bind('<Configure>', wrap)

        self.switch = ctk.CTkSegmentedButton(self, values=list(VIEWS), command=self._show)
        self.switch.pack(anchor='w', pady=(0, 6))
        self.switch.set(VIEWS[0])
        self.body = ctk.CTkFrame(self, fg_color='transparent')
        self.body.pack(fill='both', expand=True)
        self._style_trees()
        self.frames = {'Summary': self._summary_view(), 'Questions': self._questions_view(),
                       'Written': self._written_view(), 'Students': self._students_view(),
                       'Review': self._review_view(), 'Edits': self._edits_view()}
        self._show(VIEWS[0])

    def _style_trees(self):
        """ttk tables in the colors of the customtkinter theme around them."""
        mode = charts.mode()
        dark = mode == 'Dark'
        bg, fg = ('#2B2B2B', '#DCE4EE') if dark else ('#FFFFFF', '#1A1A1A')
        head = '#3A3A3A' if dark else '#E5E5E5'
        style = ttk.Style(self)
        style.theme_use('clam' if 'clam' in style.theme_names() else style.theme_use())
        style.configure('Results.Treeview', background=bg, fieldbackground=bg, foreground=fg,
                        rowheight=22, borderwidth=0)
        style.configure('Results.Treeview.Heading', background=head, foreground=fg,
                        relief='flat')
        style.map('Results.Treeview', background=[('selected', '#2A78D6')],
                  foreground=[('selected', '#FFFFFF')])
        for tree in getattr(self, '_trees', []):
            tree.tag_configure('flag', background=FLAG_FILL[mode])

    def _tree(self, parent, columns: list[tuple[str, str, int]], height: int
              ) -> tuple[ttk.Treeview, tk.Frame]:
        """A sortable table; columns are (id, heading, width), the first left-aligned.
        None of them stretches: ttk shares out a widening table's slack over its
        stretchable columns, which both blows up the one column that stretches
        and undoes the drag of a separator at the next <Configure>. The slack
        goes to an empty column at the right instead, so a width the user sets
        by hand stays set."""
        frame = tk.Frame(parent)
        tree = ttk.Treeview(frame, columns=[c for c, _, _ in columns] + [FILLER],
                            show='headings', height=height, style='Results.Treeview',
                            selectmode='browse')
        for i, (cid, heading, width) in enumerate(columns):
            tree.heading(cid, text=heading, command=lambda c=cid: self._sort(tree, c))
            tree.column(cid, width=width, minwidth=min(width, 40),
                        anchor='w' if i == 0 else 'center', stretch=False)
        tree.heading(FILLER, text='')
        tree.column(FILLER, width=0, minwidth=0, stretch=True)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        # The scrollbar first, so a narrow window narrows the table instead
        scroll.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)
        self._trees = getattr(self, '_trees', []) + [tree]
        tree.tag_configure('flag', background=FLAG_FILL[charts.mode()])
        return tree, frame

    @staticmethod
    def _sort_value(text: str):
        """A cell as a number when it reads as one ('12.5', '87.5%', '3 / 4'), else None."""
        try:
            return float(text.split(' ')[0].rstrip('%'))
        except ValueError:
            return None

    def _sort(self, tree: ttk.Treeview, col: str):
        """Sort by a column. Numbers start high to low and text A to Z; clicking
        the same heading again flips the direction. Blanks always go last."""
        values = [tree.set(iid, col) for iid in tree.get_children('')]
        numeric = any(self._sort_value(v) is not None for v in values)
        last = getattr(tree, '_sorted', None)
        descending = (not last[1]) if last and last[0] == col else numeric
        tree._sorted = (col, descending)
        self._apply_sort(tree)

    def _apply_sort(self, tree: ttk.Treeview):
        """Put the rows in the order of the tree's current sort, if it has one;
        called again after each refill so an edit doesn't undo the sort."""
        sorted_by = getattr(tree, '_sorted', None)
        if not sorted_by:
            return
        col, descending = sorted_by
        nums, texts, blank = [], [], []
        for iid in tree.get_children(''):
            text = tree.set(iid, col)
            num = self._sort_value(text)
            if not text.strip():
                blank.append(iid)
            elif num is not None:
                nums.append((num, iid))
            else:
                texts.append((text.lower(), iid))
        nums.sort(key=lambda r: r[0], reverse=descending)
        texts.sort(key=lambda r: r[0], reverse=descending)
        for i, iid in enumerate([iid for _, iid in nums + texts] + blank):
            tree.move(iid, '', i)
        # Arrow on the sorted heading only
        for cid in tree['columns']:
            text = tree.heading(cid, 'text').rstrip(' ▲▼')
            if cid == col:
                text += ' ▼' if descending else ' ▲'
            tree.heading(cid, text=text)

    def _summary_view(self):
        f = ctk.CTkFrame(self.body, fg_color='transparent')
        self.stats_grid = ctk.CTkFrame(f, fg_color='transparent')
        self.stats_grid.pack(fill='x', anchor='w')
        row = ctk.CTkFrame(f, fg_color='transparent')
        row.pack(fill='x', pady=(6, 2))
        ctk.CTkLabel(row, text='Note').pack(side='left', padx=(8, 6))
        self.adjust_note_entry = ctk.CTkEntry(row, placeholder_text='why, for the edits list')
        self.adjust_note_entry.pack(side='left', fill='x', expand=True)
        self.adjust_button = ctk.CTkButton(row, text='Apply points added', width=150,
                                           state='disabled', command=self._apply_adjustments)
        self.adjust_button.pack(side='left', padx=(6, 0))
        self.adjust_note = ctk.CTkLabel(f, text='', anchor='w', text_color='gray',
                                        font=ctk.CTkFont(size=12))
        self.adjust_note.pack(fill='x', pady=(0, 2))
        self.grade_chart = charts.GradeChart(f, height=240)
        self.grade_chart.pack(fill='both', expand=True, pady=(4, 0))
        return f

    def _questions_view(self):
        f = ctk.CTkFrame(self.body, fg_color='transparent')
        self.q_tree, frame = self._tree(f, [
            ('label', 'Question', 300), ('where', 'On sheet', 90), ('key', 'Key', 70),
            ('points', 'Points', 55), ('n', 'Students', 65), ('mean', 'Mean score', 80),
            ('r', 'Discrimination', 95), ('di', 'Canvas DI', 75)], height=9)
        self.q_tree.bind('<<TreeviewSelect>>', lambda e: self._show_question())
        detail = ctk.CTkFrame(f, fg_color='transparent')
        self.q_text = ctk.CTkLabel(detail, text='Select a question to see how it was answered. '
                                                'Shaded questions have a discrimination below '
                                                '0.2: worth rereading. Answers here are '
                                                'lettered as the exam file has them, not as any '
                                                'one version printed them.',
                                   anchor='nw', justify='left', width=300, wraplength=290)
        self.q_text.pack(side='left', fill='y', padx=(0, 8))
        self.choice_bars = charts.ChoiceBars(detail, height=170)
        self.choice_bars.pack(side='left', fill='both', expand=True)

        # The actions, on the selected question: on every version that
        # printed it when the versions were matched by bank question
        actions = ctk.CTkFrame(f, fg_color='transparent')
        one = ctk.CTkFrame(actions, fg_color='transparent')
        one.pack(fill='x')
        ctk.CTkLabel(one, text='Key').pack(side='left', padx=(0, 6))
        self.key_entry = ctk.CTkEntry(one, width=80)
        self.key_entry.pack(side='left')
        self.change_key_button = ctk.CTkButton(one, text='Change key', width=100,
                                               command=lambda: self._key_action(also=False))
        self.change_key_button.pack(side='left', padx=(6, 0))
        self.also_button = ctk.CTkButton(one, text='Also accept', width=100,
                                         command=lambda: self._key_action(also=True))
        self.also_button.pack(side='left', padx=(6, 0))
        ctk.CTkLabel(one, text='Points').pack(side='left', padx=(18, 6))
        self.q_points_entry = ctk.CTkEntry(one, width=60)
        self.q_points_entry.pack(side='left')
        self.set_points_button = ctk.CTkButton(one, text='Set points', width=90,
                                               command=lambda: self._credit_action('points'))
        self.set_points_button.pack(side='left', padx=(6, 0))
        two = ctk.CTkFrame(actions, fg_color='transparent')
        two.pack(fill='x', pady=(6, 0))
        self.full_button = ctk.CTkButton(two, text='Full credit to everyone', width=170,
                                         command=lambda: self._credit_action('full'))
        self.full_button.pack(side='left')
        self.drop_button = ctk.CTkButton(two, text='Drop question', width=120,
                                         command=lambda: self._credit_action('drop'))
        self.drop_button.pack(side='left', padx=(6, 0))
        self.written_button = ctk.CTkButton(two, text='Written answers…', width=130,
                                            state='disabled', command=self._open_written)
        self.written_button.pack(side='left', padx=(6, 0))
        ctk.CTkLabel(two, text='Note').pack(side='left', padx=(18, 6))
        self.q_note_entry = ctk.CTkEntry(two, placeholder_text='why, for the edits list')
        self.q_note_entry.pack(side='left', fill='x', expand=True)
        # Packed from the bottom up, and the table last, so a short window
        # shortens the table rather than hiding the actions
        actions.pack(side='bottom', fill='x', pady=(8, 0))
        detail.pack(side='bottom', fill='x', pady=(8, 0))
        frame.pack(fill='both', expand=True)
        self._question_buttons = (self.change_key_button, self.also_button,
                                  self.set_points_button, self.full_button, self.drop_button)
        self._enable(self._question_buttons, False)
        return f

    def _written_view(self):
        f = ctk.CTkFrame(self.body, fg_color='transparent')
        right = ctk.CTkFrame(f, fg_color='transparent')
        right.pack(side='right', fill='both', padx=(10, 0))
        left = ctk.CTkFrame(f, fg_color='transparent')
        left.pack(side='left', fill='both', expand=True)
        # Grid rather than pack, so a short window shrinks the two tables
        # together instead of squeezing out the one packed last
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1, uniform='tables')
        left.rowconfigure(1, weight=2, uniform='tables')
        self.w_tree, frame = self._tree(left, [
            ('label', 'Question', 240), ('where', 'On sheet', 80), ('mean', 'Mean score', 75)],
                                        height=5)
        frame.grid(row=0, column=0, sticky='nsew')
        self.w_tree.bind('<<TreeviewSelect>>', lambda e: self._show_written())
        self.r_tree, frame = self._tree(left, [
            ('reading', 'Read as', 170), ('student', 'Student', 130), ('grade', 'Grade', 50),
            ('where', 'On sheet', 60)], height=9)
        frame.grid(row=1, column=0, sticky='nsew', pady=(6, 0))
        self.r_tree.bind('<<TreeviewSelect>>', lambda e: self._copy_reading())

        self.w_text = ctk.CTkLabel(right, text=WRITTEN_HINT, anchor='nw', justify='left',
                                   width=270, wraplength=260)
        lists = ctk.CTkFrame(right, fg_color='transparent')
        lists.columnconfigure(0, weight=1)
        lists.rowconfigure((0, 1), weight=1, uniform='lists')
        self.full_tree, frame = self._tree(lists, [('answer', 'Full credit', 250)], height=4)
        frame.grid(row=0, column=0, sticky='nsew')
        self.partial_tree, frame = self._tree(lists, [('answer', 'Partial credit', 250)], height=4)
        frame.grid(row=1, column=0, sticky='nsew', pady=(4, 0))
        self.full_tree.bind('<<TreeviewSelect>>',
                            lambda e: self._select_key(self.full_tree, self.partial_tree))
        self.partial_tree.bind('<<TreeviewSelect>>',
                               lambda e: self._select_key(self.partial_tree, self.full_tree))
        self.w_entry = ctk.CTkEntry(right, placeholder_text='an answer to accept')
        self.w_entry.bind('<Return>', lambda e: self._written_add('full'))
        buttons = ctk.CTkFrame(right, fg_color='transparent')
        self.add_full_button = ctk.CTkButton(buttons, text='Add full', width=80,
                                             command=lambda: self._written_add('full'))
        self.add_full_button.pack(side='left')
        self.add_partial_button = ctk.CTkButton(buttons, text='Add partial', width=90,
                                                command=lambda: self._written_add('partial'))
        self.add_partial_button.pack(side='left', padx=(6, 0))
        self.remove_key_button = ctk.CTkButton(buttons, text='Remove', width=80,
                                               command=self._written_remove)
        self.remove_key_button.pack(side='left', padx=(6, 0))
        self.w_note_entry = ctk.CTkEntry(right, placeholder_text='note, for the edits list')
        # From the bottom up, the lists last, as on the other views
        self.w_note_entry.pack(side='bottom', fill='x', pady=(6, 0))
        buttons.pack(side='bottom', fill='x', pady=(6, 0))
        self.w_entry.pack(side='bottom', fill='x', pady=(6, 0))
        self.w_text.pack(side='top', fill='x')
        lists.pack(fill='both', expand=True, pady=(4, 0))
        self._enable((self.add_full_button, self.add_partial_button, self.remove_key_button), False)
        return f

    def _students_view(self):
        f = ctk.CTkFrame(self.body, fg_color='transparent')
        right = ctk.CTkFrame(f, fg_color='transparent')
        right.pack(side='right', fill='both', padx=(10, 0))
        left = ctk.CTkFrame(f, fg_color='transparent')
        left.pack(side='left', fill='both', expand=True)
        self.s_tree, frame = self._tree(left, [
            ('name', 'Student', 170), ('id', 'ID', 80), ('version', 'Version', 60),
            ('total', 'Total', 60), ('adjusted', 'Adjusted', 70), ('pct', '%', 60)], height=16)
        frame.pack(fill='both', expand=True)
        self.s_tree.bind('<<TreeviewSelect>>', lambda e: self._show_student())
        self.student_label = ctk.CTkLabel(right, text='Select a student.', anchor='w',
                                          font=ctk.CTkFont(weight='bold'))
        self.student_label.pack(fill='x')
        # A student who bubbled the wrong version in the sheet's header was
        # graded against the wrong key; this scores their sheet as the version
        # it really was. Only shown when the scan had several versions.
        self.version_row = ctk.CTkFrame(right, fg_color='transparent')
        ctk.CTkLabel(self.version_row, text='Scored as version').pack(side='left', padx=(0, 6))
        self.version_menu = ctk.CTkOptionMenu(self.version_row, values=[''], width=70)
        self.version_menu.pack(side='left')
        self.version_button = ctk.CTkButton(self.version_row, text='Change', width=70,
                                            command=self._change_version)
        self.version_button.pack(side='left', padx=(6, 0))
        self.a_tree, frame = self._tree(right, [
            ('q', 'Question', 80), ('ans', 'Answer', 70), ('key', 'Key', 70),
            ('pts', 'Points', 80)], height=13)
        answers = frame
        self.a_tree.bind('<<TreeviewSelect>>', lambda e: self._show_answer())
        row = ctk.CTkFrame(right, fg_color='transparent')
        ctk.CTkLabel(row, text='Points').pack(side='left', padx=(0, 6))
        self.o_points_entry = ctk.CTkEntry(row, width=60)
        self.o_points_entry.pack(side='left')
        self.override_button = ctk.CTkButton(row, text='Set', width=60,
                                             command=self._set_override)
        self.override_button.pack(side='left', padx=(6, 0))
        self.clear_override_button = ctk.CTkButton(row, text='Clear', width=60,
                                                   command=self._clear_override)
        self.clear_override_button.pack(side='left', padx=(6, 0))
        answer_row = ctk.CTkFrame(right, fg_color='transparent')
        ctk.CTkLabel(answer_row, text='Answer').pack(side='left', padx=(0, 6))
        self.o_answer_entry = ctk.CTkEntry(answer_row, width=60)
        self.o_answer_entry.pack(side='left')
        self.answer_button = ctk.CTkButton(answer_row, text='Set', width=60,
                                           command=self._set_student_answer)
        self.answer_button.pack(side='left', padx=(6, 0))
        self.o_note_entry = ctk.CTkEntry(right, placeholder_text='note, for the edits list')
        legend = ctk.CTkLabel(right, text='* points set by hand, † answer set by hand. Answers '
                                          'are lettered as this student\'s version printed them.',
                              anchor='w', justify='left', wraplength=250, text_color='gray',
                              font=ctk.CTkFont(size=12))
        self._enable((self.override_button, self.clear_override_button, self.answer_button), False)
        self.answer_detail = ctk.CTkLabel(right, text='', anchor='nw', justify='left',
                                          width=260, wraplength=250, text_color='gray',
                                          font=ctk.CTkFont(size=12))
        self.marked_button = ctk.CTkButton(right, text='Open marked sheet', width=160,
                                           state='disabled', command=self._open_marked)
        # From the bottom up, the answers table last, as on Questions
        self.marked_button.pack(side='bottom', anchor='e', pady=(4, 0))
        legend.pack(side='bottom', fill='x')
        self.o_note_entry.pack(side='bottom', fill='x', pady=(6, 0))
        row.pack(side='bottom', fill='x')
        answer_row.pack(side='bottom', fill='x', pady=(0, 4))
        self.answer_detail.pack(side='bottom', fill='x', pady=(4, 2))
        answers.pack(fill='both', expand=True, pady=(4, 6))
        return f

    def _review_view(self):
        f = ctk.CTkFrame(self.body, fg_color='transparent')
        right = ctk.CTkFrame(f, fg_color='transparent')
        right.pack(side='right', fill='both', padx=(10, 0))
        left = ctk.CTkFrame(f, fg_color='transparent')
        left.pack(side='left', fill='both', expand=True)
        self.v_tree, frame = self._tree(left, [
            ('student', 'Student', 150), ('kind', 'Alert', 100), ('field', 'Row', 55),
            ('read', 'Answer', 65), ('done', 'Reviewed', 70)], height=16)
        frame.pack(fill='both', expand=True)
        self.v_tree.bind('<<TreeviewSelect>>', lambda e: self._show_alert())
        self.alert_label = ctk.CTkLabel(right, text=REVIEW_HINT, anchor='w', justify='left',
                                        width=SHOWN_WIDTH, wraplength=SHOWN_WIDTH,
                                        font=ctk.CTkFont(size=12))
        # A plain tk label holds the picture; CTkLabel would rescale it
        self.alert_image = tk.Label(right, bd=0)
        letters = ctk.CTkFrame(right, fg_color='transparent')
        ctk.CTkLabel(letters, text='Answer').pack(side='left', padx=(0, 6))
        self.letter_buttons = {}
        for lab in 'ABCDEF':
            b = ctk.CTkButton(letters, text=lab, width=32, command=lambda l=lab: self._toggle(l))
            b.pack(side='left', padx=(0, 3))
            self.letter_buttons[lab] = b
        self._picked = set()
        self._settable, self._scanned, self._correction = False, '', None
        self.v_note_entry = ctk.CTkEntry(right, placeholder_text='note, for the edits list')
        row = ctk.CTkFrame(right, fg_color='transparent')
        # One button, its label following the letters: Keep as read while they
        # are the scanner's reading, Set answer once they differ
        self.review_button = ctk.CTkButton(row, text='Keep as read', width=120,
                                           command=self._review_action)
        self.review_button.pack(side='left')
        self.page_button = ctk.CTkButton(row, text='Whole page', width=100,
                                         command=self._toggle_page)
        self.page_button.pack(side='left', padx=(6, 0))
        # From the bottom up, so a short window takes room from the picture
        row.pack(side='bottom', fill='x', pady=(6, 0))
        self.v_note_entry.pack(side='bottom', fill='x', pady=(6, 0))
        letters.pack(side='bottom', fill='x')
        self.alert_label.pack(side='top', fill='x')
        self.alert_image.pack(side='top', anchor='w', pady=(6, 4))
        self._whole_page = False
        self._enable((self.review_button, self.page_button), False)
        self._enable(self.letter_buttons.values(), False)
        return f

    def _edits_view(self):
        f = ctk.CTkFrame(self.body, fg_color='transparent')
        self.e_tree, frame = self._tree(f, [
            ('what', 'Edit', 330), ('note', 'Note', 220), ('time', 'Made', 130)], height=14)
        self.e_tree.bind('<<TreeviewSelect>>', lambda e: self._show_edit())
        ctk.CTkLabel(f, text='Edits apply in this order: written answers, version changes, key '
                             'changes, credit, points set by hand, then points added. Deleting an edit undoes it. Shaded '
                             'edits matched nothing in these results.',
                     anchor='w', justify='left', text_color='gray', wraplength=640,
                     font=ctk.CTkFont(size=12)).pack(side='bottom', fill='x', pady=(6, 0))
        row = ctk.CTkFrame(f, fg_color='transparent')
        row.pack(side='bottom', fill='x', pady=(6, 0))
        ctk.CTkLabel(row, text='Note').pack(side='left', padx=(0, 6))
        self.e_note_entry = ctk.CTkEntry(row)
        self.e_note_entry.pack(side='left', fill='x', expand=True)
        self.save_note_button = ctk.CTkButton(row, text='Save note', width=100,
                                              command=self._save_note)
        self.save_note_button.pack(side='left', padx=(6, 0))
        self.delete_button = ctk.CTkButton(row, text='Delete edit', width=100,
                                           fg_color=ERROR_COLOR, hover_color=('#962D22', '#C9584B'),
                                           command=self._delete_edit)
        self.delete_button.pack(side='left', padx=(6, 0))
        frame.pack(fill='both', expand=True)
        self._enable((self.save_note_button, self.delete_button), False)
        return f

    @staticmethod
    def _enable(buttons, on: bool):
        for b in buttons:
            b.configure(state='normal' if on else 'disabled')

    def _show(self, view: str):
        for name, frame in self.frames.items():
            if name == view:
                frame.pack(fill='both', expand=True)
            else:
                frame.pack_forget()

    # ── Loading ────────────────────────────────────────────────────────────

    def _choose(self):
        folder = filedialog.askdirectory(title='Choose the exam folder or a results folder',
                                         initialdir=exam_folder.start_in())
        if folder and self.open(folder):
            exam_folder.set_current(self.res.outdir)

    def _switch_scan(self, name: str):
        path = self._scan_paths.get(name)
        if path and (self.res is None or path != self.res.outdir):
            self.open(path)

    def _fill_scan_menu(self):
        scans = self.res.scans
        self._scan_paths = {p.name: p for p in scans}
        if len(scans) > 1:
            self.scan_menu.configure(values=list(self._scan_paths))
            self.scan_menu.set(self.res.outdir.name)
            self.scan_menu.pack(side='left', padx=(6, 0), before=self.export_button)
        else:
            self.scan_menu.pack_forget()

    def open(self, outdir) -> bool:
        """Show the results in an outputs folder; False, with the reason in
        the log, when it holds none."""
        if not outdir:
            return False
        try:
            res = rm.open_folder(outdir)
        except ValueError as exc:
            self.log_fn(str(exc))
            return False
        self._load(res)
        self._say('')
        return True

    def _load(self, res: rm.Results):
        """Show res, keeping whatever question, student, and edit was selected
        when it is the same folder again."""
        same = self.res is not None and self.res.outdir == res.outdir
        keep = (self._selected(self.q_tree, '_questions', lambda q: q.label),
                self._selected(self.s_tree, '_students', _who),
                self._selected(self.a_tree, '_answers', lambda a: a.question),
                self._selected(self.e_tree, '_edits', lambda e: e['id']),
                self._selected(self.w_tree, '_written_qs', lambda q: q.label),
                self._selected(self.v_tree, '_alerts', lambda a: a.id)) if same else (None,) * 6
        self.res = res
        self.folder_entry.delete(0, 'end')
        self.folder_entry.insert(0, str(res.outdir))
        self._fill_scan_menu()
        self._style_trees()
        self._fill_status()
        self._fill_summary()
        self._fill_questions()
        self._fill_written()
        self._fill_students()
        self._fill_review()
        self._fill_edits()
        self._fill_switch()
        for tree in self._trees:
            if not same:
                tree._sorted = None     # a new folder opens in its own order
            self._apply_sort(tree)
        self.export_button.configure(state='normal')
        q, s, a, e, w, v = keep
        self._reselect(self.q_tree, '_questions', lambda x: x.label, q, self._show_question)
        if self._reselect(self.s_tree, '_students', _who, s, self._show_student):
            self._reselect(self.a_tree, '_answers', lambda x: x.question, a, self._show_answer)
        self._reselect(self.e_tree, '_edits', lambda x: x['id'], e, self._show_edit)
        self._reselect(self.w_tree, '_written_qs', lambda x: x.label, w, self._show_written)
        self._reselect(self.v_tree, '_alerts', lambda x: x.id, v, self._show_alert)

    def _selected(self, tree, table: str, ident):
        sel = tree.selection()
        rows = getattr(self, table, {})
        return ident(rows[sel[0]]) if sel and sel[0] in rows else None

    def _reselect(self, tree, table: str, ident, wanted, show) -> bool:
        if wanted is None:
            return False
        for iid, row in getattr(self, table, {}).items():
            if ident(row) == wanted:
                tree.selection_set(iid)
                tree.see(iid)
                show()          # now, not on the event, so what follows sees it
                return True
        return False

    def _say(self, text: str, error: bool = False):
        """The last action's outcome, after whether the edits are exported."""
        res = self.res
        parts = []
        if res is not None:
            if res.unexported:
                parts.append('Edits made since the last export: Export rewrites gradebook.xlsx '
                             'and canvas_upload.csv with them.')
            elif res.edits:
                parts.append('gradebook.xlsx and canvas_upload.csv carry every edit.')
        if text:
            parts.append(text)
        color = ERROR_COLOR if error else PENDING_COLOR if res is not None and res.unexported \
            else ('gray20', 'gray80')
        self.notice.configure(text='  '.join(parts), text_color=color)

    def _edit(self, make, done: str = '', clear=None):
        """Run one edit (make returns the results opened again), then show
        them and empty the note entry clear. done is what to report, or a
        function that works it out once the edit is made. False when the
        edit could not be made."""
        if self.res is None:
            return False
        try:
            res = make()
        except ValueError as exc:
            self._say(str(exc), error=True)
            return False
        except OSError as exc:
            self._say(f'Could not save the edit: {exc}', error=True)
            return False
        if clear is not None:
            clear.delete(0, 'end')
        self._load(res)
        self._say(done() if callable(done) else done)
        return True

    def _fill_status(self):
        res = self.res
        n = sum(len(g.students) for g in res.graded)
        parts = [res.title or exam_folder.home(res.outdir).name,
                 f'{n} students' + (f', {len(res.graded)} versions' if res.multi else '')]
        if res.edits:
            parts.append(f'{len(res.edits)} edit{"s" if len(res.edits) != 1 else ""} applied')
        if res.problems:
            parts.append(f'{len(res.problems)} edit(s) matched nothing (see the log)')
            for msg in res.problems:
                self.log_fn(msg)
        if res.legacy:
            parts.append('scanned before grading settings were recorded: a key change would '
                         'rescore with the Scan tab\'s defaults')
        self.status.configure(text='  ·  '.join(parts))

    def _fill_summary(self):
        res = self.res
        for w in self.stats_grid.winfo_children():
            w.destroy()
        adjusted = bool(res.adjust)
        cols = rm.columns(res)
        bold = ctk.CTkFont(weight='bold')
        header = []
        for c in cols:
            header += [c.label] + (['Adjusted'] if adjusted else [])
        for j, text in enumerate([''] + header):
            ctk.CTkLabel(self.stats_grid, text=text, font=bold).grid(
                row=0, column=j, padx=8, sticky='e' if j else 'w')
        # Points added, under each column as in the gradebook: the class, then
        # each version, a student getting the class's plus their version's
        ctk.CTkLabel(self.stats_grid, text='Points added').grid(row=1, column=0, padx=8,
                                                                sticky='w')
        self.adjust_entries = {}
        versions = [''] + ([g.version for g in res.graded] if res.multi else [])
        for j, v in enumerate(versions):
            entry = ctk.CTkEntry(self.stats_grid, width=70, justify='right')
            entry.insert(0, _fmt(res.adjust.get(v, 0)))
            entry.bind('<Return>', lambda e: self._apply_adjustments())
            entry.grid(row=1, column=1 + j * (2 if adjusted else 1),
                       columnspan=2 if adjusted else 1, padx=8, pady=(2, 4), sticky='e')
            self.adjust_entries[v] = entry
        self.adjust_button.configure(state='normal')
        rows = [('Students', lambda s, p: _fmt(s['n'])),
                ('Points possible', lambda s, p: _fmt(p) if p else 'varies'),
                ('Mean', lambda s, p: _with_pct(s['mean'], p)),
                ('Median', lambda s, p: _with_pct(s['median'], p)),
                ('Standard deviation', lambda s, p: _fmt(s['sd'])),
                ('Highest', lambda s, p: _with_pct(s['highest'], p)),
                ('Lowest', lambda s, p: _with_pct(s['lowest'], p))]
        for i, (label, show) in enumerate(rows, 2):
            ctk.CTkLabel(self.stats_grid, text=label).grid(row=i, column=0, padx=8, sticky='w')
            values = []
            for c in cols:
                values.append(show(c.before, c.possible))
                if adjusted:
                    values.append(show(c.after, c.possible))
            for j, v in enumerate(values, 1):
                ctk.CTkLabel(self.stats_grid, text=v).grid(row=i, column=j, padx=8, sticky='e')
        i = len(rows) + 2
        ctk.CTkLabel(self.stats_grid, text="Reliability (Cronbach's alpha)").grid(
            row=i, column=0, padx=8, sticky='w')
        for j, c in enumerate(cols):
            ctk.CTkLabel(self.stats_grid, text=_fmt(c.alpha)).grid(
                row=i, column=1 + j * (2 if adjusted else 1), padx=8, sticky='e')

        if adjusted:
            parts = [f'{"Everyone" if v == "" else "Version " + v} +{_fmt(p)}'
                     for v, p in sorted(res.adjust.items())]
            self.adjust_note.configure(text='Adjustments: ' + ', '.join(parts)
                                       + '. Not capped at the points possible.')
        else:
            self.adjust_note.configure(text='Type points to add (a negative number takes '
                                            'points away) and apply them.')
        before, after = rm.grade_counts(res)
        bands = [b[0] for b in analysis.BANDS]
        series = [('Unadjusted', [before[b] for b in bands], charts.UNADJUSTED_COLOR)]
        if adjusted:
            series.append(('Adjusted', [after[b] for b in bands], charts.ADJUSTED_COLOR))
        else:
            series = [('Students', series[0][1], charts.ADJUSTED_COLOR)]
        self.grade_chart.set_data(bands, series)

    def _fill_questions(self):
        self.q_tree.delete(*self.q_tree.get_children())
        self._questions = {}
        for i, q in enumerate(rm.questions(self.res)):
            iid = str(i)
            self._questions[iid] = q
            # The number the question was on the sheet, then as much of what it
            # asked as fits: a list of identifiers alone says nothing
            asked = _one_line(q.text)
            self.q_tree.insert('', 'end', iid=iid, tags=('flag',) if q.flagged else (), values=(
                f'{q.label}   {asked}'.rstrip(), q.where, q.key, _fmt(q.points), q.n,
                _fmt(q.mean), _fmt(q.r), _fmt(q.di)))
        self.choice_bars.set_data([], set())
        self._enable(self._question_buttons + (self.written_button,), False)

    def _question(self) -> rm.Question | None:
        sel = self.q_tree.selection()
        return self._questions.get(sel[0]) if sel else None

    def _show_question(self):
        q = self._question()
        if q is None:
            return
        self._enable(self._question_buttons, True)
        self._enable((self.change_key_button, self.also_button), not q.written)
        self._enable((self.written_button,), q.written)
        for entry, value in ((self.key_entry, '' if q.written else q.key.replace(' or ', ', ')),
                             (self.q_points_entry, _fmt(q.points))):
            entry.delete(0, 'end')
            entry.insert(0, value)
        lines = [f'{q.label}  ({q.where})']
        if q.text:
            lines.append(q.text)
        lines.append(f'Key: {q.labeled_key}')
        if q.written:
            lines.append('Written: its acceptable answers change on the Written view.')
        elif not q.options:
            lines.append('The key recorded no answer text for this question, so its choices '
                         'are shown as letters.')
        self.q_text.configure(text='\n'.join(lines))
        if q.written:
            # A written answer's 'choices' are the grader's CC, CX, and the rest
            labels = {'CC': 'Full credit', 'CX': 'Half credit'}
            rows = [(labels.get(k, 'No credit'), v) for k, v in q.counts.items()]
            merged = {}
            for k, v in rows:
                merged[k] = merged.get(k, 0) + v
            self.choice_bars.set_data(list(merged.items()), {'Full credit'})
        else:
            keys = {ch for k in q.key.split(' or ') for ch in k}
            self.choice_bars.set_data([(ch, n, q.choice_text(ch))
                                       for ch, n in q.counts.items()], keys)

    def _fill_written(self):
        """The written questions, and the view listed only when there are some."""
        self.w_tree.delete(*self.w_tree.get_children())
        self._written_qs = {}
        for i, q in enumerate(q for q in self._questions.values() if q.written):
            iid = str(i)
            self._written_qs[iid] = q
            self.w_tree.insert('', 'end', iid=iid, values=(
                f'{q.label}   {_one_line(q.text)}'.rstrip(), q.where, _fmt(q.mean)))
        self._clear_written()
        self.w_text.configure(text=WRITTEN_HINT)
        self._enable((self.add_full_button, self.add_partial_button), False)

    def _clear_written(self):
        for tree in (self.full_tree, self.partial_tree, self.r_tree):
            tree.delete(*tree.get_children())
        self._written_keys = {}
        self._enable((self.remove_key_button,), False)

    def _written_q(self) -> rm.Question | None:
        sel = self.w_tree.selection()
        return self._written_qs.get(sel[0]) if sel else None

    def _show_written(self):
        q = self._written_q()
        if q is None:
            return
        self._clear_written()
        self._enable((self.add_full_button, self.add_partial_button), True)
        self.w_text.configure(text=f'{q.label}  ({q.where})\n{_one_line(q.text, 120)}'.rstrip())
        for i, k in enumerate(rm.written_keys(self.res, q)):
            iid = str(i)
            self._written_keys[iid] = k
            tree = self.full_tree if k.grade == 'full' else self.partial_tree
            tree.insert('', 'end', iid=iid,
                        values=(k.answer + ('   (added)' if k.edit_id else ''),))
        for r in rm.written_rows(self.res, q):
            self.r_tree.insert('', 'end', values=(r.text, r.student, r.grade, r.where))

    def _select_key(self, tree, other):
        """One answer selected across the two lists, for Remove."""
        if tree.selection():
            other.selection_remove(*other.selection())
            self._enable((self.remove_key_button,), True)

    def _copy_reading(self):
        """A student's reading, ready to accept or to correct first."""
        sel = self.r_tree.selection()
        if sel:
            self.w_entry.delete(0, 'end')
            self.w_entry.insert(0, self.r_tree.set(sel[0], 'reading'))

    def _open_written(self):
        """From the Questions view, the selected question's answers."""
        q = self._question()
        iid = next((i for i, w in self._written_qs.items() if q and w.label == q.label), None)
        if iid is None:
            return
        self.switch.set('Written')
        self._show('Written')
        self.w_tree.selection_set(iid)
        self.w_tree.see(iid)
        self._show_written()

    def _fill_students(self):
        self.s_tree.delete(*self.s_tree.get_children())
        self._students = {}
        for i, s in enumerate(rm.students(self.res)):
            iid = str(i)
            self._students[iid] = s
            pct = s.adjusted / s.possible if s.possible else None
            version = s.version + (f' (read {s.read_as})' if s.read_as else '')
            self.s_tree.insert('', 'end', iid=iid, values=(
                s.name, s.student_id, version, _fmt(s.total), _fmt(s.adjusted),
                f'{pct:.1%}' if pct is not None else ''))
        self.a_tree.delete(*self.a_tree.get_children())
        self._answers = {}
        self.student_label.configure(text='Select a student.')
        self.answer_detail.configure(text='')
        self.marked_button.configure(state='disabled')
        self._enable((self.override_button, self.clear_override_button, self.answer_button), False)
        # The version control is only of use when the scan had several
        if self.res.multi:
            self.version_menu.configure(values=[g.version for g in self.res.graded])
            self.version_row.pack(after=self.student_label, fill='x', pady=(4, 0))
        else:
            self.version_row.pack_forget()

    def _student(self) -> rm.Student | None:
        sel = self.s_tree.selection()
        return self._students.get(sel[0]) if sel else None

    def _show_student(self):
        sel = self.s_tree.selection()
        if not sel:
            return
        s = self._students[sel[0]]
        where = ''
        if self.res.multi:
            where = f'  ·  Version {s.version}'
            if s.read_as:
                where += f', bubbled as {s.read_as}'
        self.student_label.configure(text=s.name + where)
        if self.res.multi:
            self.version_menu.set(s.version)
        self.a_tree.delete(*self.a_tree.get_children())
        self._answers = {}
        self.answer_detail.configure(text='')
        self._enable((self.override_button, self.clear_override_button, self.answer_button), False)
        for i, a in enumerate(rm.answers(self.res, s.version, s.row)):
            if a.possible is None:
                pts = 'dropped' if a.earned is not None else ''
            elif a.earned is None:
                pts = 'not on form'
            else:
                pts = f'{_fmt(a.earned)} / {_fmt(a.possible)}' + (' *' if a.overridden else '')
            wrong = a.earned is not None and a.possible and a.earned < a.possible
            self._answers[str(i)] = a
            shown = a.answer + (' †' if a.corrected else '')
            self.a_tree.insert('', 'end', iid=str(i), values=(a.question, shown, a.key, pts),
                               tags=('flag',) if wrong else ())
        self._apply_sort(self.a_tree)
        pages = rm.marked_pages(self.res, s.version, s.row)
        self._marked = pages
        self.marked_button.configure(state='normal' if pages else 'disabled')

    def _answer(self) -> rm.Answer | None:
        sel = self.a_tree.selection()
        return self._answers.get(sel[0]) if sel else None

    def _show_answer(self):
        a = self._answer()
        if a is None:
            return
        lines = [f'{a.question}  {a.text}'.rstrip()] if a.text else [a.question]
        lines.append(f'Answered: {a.answer_text or "blank"}')
        lines.append(f'Key: {a.key_text}')
        self.answer_detail.configure(text='\n'.join(lines))
        # Not on the student's form, or dropped: there are no points to set
        settable = a.earned is not None and a.possible is not None
        self._enable((self.override_button,), settable)
        self._enable((self.clear_override_button,), a.overridden)
        self.o_points_entry.delete(0, 'end')
        if settable:
            self.o_points_entry.insert(0, _fmt(a.earned))
        # A bubbled answer on the student's form can be set to what the sheet shows
        bubbled = a.earned is not None and a.key != 'written'
        self._enable((self.answer_button,), bubbled)
        self.o_answer_entry.delete(0, 'end')
        if bubbled:
            self.o_answer_entry.insert(0, a.answer)

    def _open_marked(self):
        for page in getattr(self, '_marked', []):
            open_file(page)

    # ── Edits ──────────────────────────────────────────────────────────────

    @staticmethod
    def _note(entry) -> str:
        return entry.get().strip()

    def _apply_adjustments(self):
        try:
            points = {v: _number(e.get(), 'Points added') for v, e in self.adjust_entries.items()}
        except ValueError as exc:
            self._say(str(exc), error=True)
            return
        if all(p == self.res.adjust.get(v, 0) for v, p in points.items()):
            self._say('The points added are unchanged.')
            return
        note = self._note(self.adjust_note_entry)
        self._edit(lambda: rm.set_adjustments(self.res, points, note), 'Points added applied.',
                   self.adjust_note_entry)

    def _key_action(self, also: bool):
        q = self._question()
        if q is None:
            return
        try:
            keys = rm.parse_keys(self.key_entry.get())
        except ValueError as exc:
            self._say(str(exc), error=True)
            return
        note = self._note(self.q_note_entry)
        left = len(rm.overrides_on(self.res, q))
        done = f'{q.label}: {"also accepting" if also else "key changed to"} {" or ".join(keys)}.'
        if left:
            done += (f' {left} point{"s" if left != 1 else ""} set by hand on this question '
                     'still stand over the new key.')
        self._edit(lambda: rm.add(self.res, rm.key_edit(self.res, q, keys, also, note)), done,
                   self.q_note_entry)

    def _credit_action(self, action: str):
        q = self._question()
        if q is None:
            return
        try:
            points = _number(self.q_points_entry.get()) if action == 'points' else None
        except ValueError as exc:
            self._say(str(exc), error=True)
            return
        note = self._note(self.q_note_entry)
        done = {'full': f'{q.label}: full credit to everyone who had it.',
                'drop': f'{q.label} dropped. Delete the edit on the Edits view to bring it back.',
                'points': f'{q.label} is worth {_fmt(points)} points.'}[action]
        self._edit(lambda: rm.add(self.res, rm.credit_edit(self.res, q, action, points, note)),
                   done, self.q_note_entry)

    def _set_override(self):
        s, a = self._student(), self._answer()
        if s is None or a is None:
            return
        try:
            points = _number(self.o_points_entry.get())
        except ValueError as exc:
            self._say(str(exc), error=True)
            return
        note = self._note(self.o_note_entry)
        self._edit(lambda: rm.add(self.res, rm.override_edit(
            self.res, s.version, s.row, a.question, points, note)),
                   f'{s.name}, {a.question}: {_fmt(points)} points.', self.o_note_entry)

    def _written_add(self, grade: str):
        q = self._written_q()
        if q is None:
            return
        before, answer = self.res, ' '.join(self.w_entry.get().split())
        note = self._note(self.w_note_entry)
        made = {}

        def make():
            made['res'] = rm.add(before, rm.written_edit(before, q, answer, grade, note))
            return made['res']

        def done():
            n = rm.grades_changed(before, made['res'], q)
            changed = f'{n} grade{"s" if n != 1 else ""} changed.' if n else \
                'No student\'s reading is exactly that answer, so no grade changed.'
            return f'{q.label}: "{answer}" accepted for {grade} credit. {changed}'

        if self._edit(make, done, self.w_note_entry):
            self.w_entry.delete(0, 'end')

    def _written_remove(self):
        q = self._written_q()
        sel = self.full_tree.selection() + self.partial_tree.selection()
        if q is None or not sel:
            return
        key = self._written_keys[sel[0]]
        before, note = self.res, self._note(self.w_note_entry)
        made = {}

        def make():
            made['res'] = rm.remove_written(before, q, key, note)
            return made['res']

        def done():
            n = rm.grades_changed(before, made['res'], q)
            changed = f'{n} grade{"s" if n != 1 else ""} changed.' if n else 'No grade changed.'
            return f'{q.label}: "{key.answer}" taken off the list. {changed}'

        self._edit(make, done, self.w_note_entry)

    def _change_version(self):
        """Score the selected student's sheet as the version it really was."""
        s = self._student()
        if s is None:
            return
        to = self.version_menu.get()
        note = self._note(self.o_note_entry)
        done = (f'{s.name} scored as version {to}. Their answers are as the scan read them, so '
                'if the two versions group their answer rows differently, rescan that sheet '
                'instead.')
        self._edit(lambda: rm.add(self.res, rm.version_edit(self.res, s, to, note)), done,
                   self.o_note_entry)

    def _clear_override(self):
        s, a = self._student(), self._answer()
        if s is None or a is None:
            return
        ids = [e['id'] for e in self.res.edits if e['type'] == 'override'
               and e.get('version') == s.version and str(e.get('row')) == s.row
               and e.get('question') == a.question]
        self._edit(lambda: rm.delete(self.res, ids), f'{s.name}, {a.question}: scored as graded.')

    def _fill_switch(self):
        """List Written only when there are written questions, and Review only
        when the scan left alerts."""
        current = self.switch.get()
        views = [v for v in VIEWS if (v != 'Written' or self._written_qs)
                 and (v != 'Review' or self._alerts)]
        self.switch.configure(values=views)
        if current not in views:
            current = VIEWS[0]
            self._show(current)
        self.switch.set(current)

    # ── Review ─────────────────────────────────────────────────────────────

    def _fill_review(self):
        self.v_tree.delete(*self.v_tree.get_children())
        self._alerts, self._alert_students = {}, {}
        self._pages = {}
        listed = alerts.load(self.res.outdir)
        done = alerts.reviewed(self.res.outdir)
        corrected = {(e.get('version'), str(e.get('row')), e.get('question'))
                     for e in self.res.edits if e['type'] == 'answer'}
        self._pps = rm.alert_pages_per_student(self.res) if listed else 1
        for i, a in enumerate(listed):
            iid = str(i)
            s = rm.alert_student(self.res, a)
            self._alerts[iid] = a
            self._alert_students[iid] = s
            read, fixed = '', False
            if s is not None and a.question:
                answer = next((x for x in rm.answers(self.res, s.version, s.row)
                               if x.question == a.field), None)
                if answer is not None:
                    read = answer.answer + (' †' if answer.corrected else '')
                    fixed = answer.corrected
            reviewed = a.id in done or fixed
            self.v_tree.insert('', 'end', iid=iid, tags=() if reviewed else ('flag',), values=(
                s.name if s else (a.name or '—'), a.kind.title(), a.field, read,
                '✓' if reviewed else ''))
        self._clear_alert()

    def _clear_alert(self):
        self.alert_label.configure(text=REVIEW_HINT)
        self.alert_image.configure(image='')
        self.alert_image.image = None
        self._picked = set()
        self._paint_letters()
        self.review_button.configure(text='Keep as read')
        self._enable((self.review_button, self.page_button), False)
        self._enable(self.letter_buttons.values(), False)

    def _alert(self):
        sel = self.v_tree.selection()
        if not sel or sel[0] not in self._alerts:
            return None, None
        return self._alerts[sel[0]], self._alert_students[sel[0]]

    def _show_alert(self):
        a, s = self._alert()
        if a is None:
            return
        who = f'{s.name}, version {s.version}' if s and self.res.multi else (s.name if s else '')
        lines = [a.text]
        if s is None and a.scan is not None:
            lines.append('No student in the results matches this alert.')
        elif who:
            lines.append(f'In the results as {who}.')
        self.alert_label.configure(text='\n'.join(lines))
        self._whole_page = False
        self._draw_alert()
        # Letters: the row's own bubbles, preset to the answer as it now stands
        answer = None
        if s is not None and a.question:
            answer = next((x for x in rm.answers(self.res, s.version, s.row)
                           if x.question == a.field), None)
        settable = answer is not None and answer.earned is not None and answer.key != 'written'
        self._settable = settable
        self._scanned, self._correction = (
            rm.answer_correction(self.res, s.version, s.row, a.field) if settable else ('', None))
        self._picked = set(answer.answer.replace('-', '')) if settable else set()
        labels = set(b[0] for b in self._alert_row) or set('ABCDEF')
        for lab, b in self.letter_buttons.items():
            b.configure(state='normal' if settable and lab in labels else 'disabled')
        self._paint_letters()
        self._enable((self.page_button,), self._alert_page is not None)

    def _review_state(self) -> str:
        """What the one button does now:
        set     the letters differ from the scanner's reading and from any answer set
        keep    they are the reading: mark reviewed, and delete any answer set
        set_already  they are the answer already set: nothing to do
        unreview     a reviewed alert with nothing changed: take the mark back"""
        a, _ = self._alert()
        if a is None:
            return ''
        reviewed = a.id in alerts.reviewed(self.res.outdir)
        if not self._settable:
            return 'unreview' if reviewed else 'keep'
        picked = ''.join(sorted(self._picked)) or '-'
        if picked != self._scanned:
            if self._correction and picked == self._correction.get('answer'):
                return 'set_already'
            return 'set'
        return 'unreview' if reviewed and not self._correction else 'keep'

    def _paint_review_button(self):
        state = self._review_state()
        text = {'set': 'Set answer', 'keep': 'Keep as read', 'set_already': 'Answer set',
                'unreview': 'Not reviewed'}.get(state, 'Keep as read')
        self.review_button.configure(text=text)
        self._enable((self.review_button,), state in ('set', 'keep', 'unreview'))

    def _page(self, path):
        from PIL import Image
        if path not in self._pages:
            self._pages[path] = Image.open(path).convert('RGB')
        return self._pages[path]

    def _draw_alert(self):
        """The flagged row cut from the sheet, the flagged bubble circled; or
        the whole page."""
        from PIL import ImageDraw
        a, _ = self._alert()
        self._alert_row, self._alert_page = [], None
        path = alerts.page_path(self.res.outdir, a, self._pps) if a else None
        if path is None:
            self.alert_image.configure(image='')
            self.alert_image.image = None
            return
        try:
            page = self._page(path)
        except OSError:
            return
        self._alert_page = path
        import numpy as np
        row = alerts.bubble_row(a, None if a.bubbles else np.asarray(page.convert('L')),
                                self.res.outdir)
        self._alert_row = row
        if self._whole_page or not row:
            shown, hit = page.copy(), next(((b[1], b[2]) for b in row if b[0] == a.label), None)
            self.page_button.configure(text='Close up' if row else 'Whole page')
        else:
            shown, hit = alerts.crop(page, row, a.label)
            shown = shown.copy()
            self.page_button.configure(text='Whole page')
        if hit is not None:
            # Scaled down about 3x on the whole page, so drawn bigger there
            r, w = (30, 8) if self._whole_page or not row else (15, 3)
            ImageDraw.Draw(shown).ellipse((hit[0] - r, hit[1] - r, hit[0] + r, hit[1] + r),
                                          outline=MARK_COLOR, width=w)
        tallest = SHOWN_HEIGHT[1] if self._whole_page or not row else SHOWN_HEIGHT[0]
        scale = min(SHOWN_WIDTH / shown.width, tallest / shown.height)
        shown = shown.resize((max(1, int(shown.width * scale)), max(1, int(shown.height * scale))))
        from openQ import _pil_to_tkphoto
        photo = _pil_to_tkphoto(shown, master=self.alert_image)
        self.alert_image.configure(image=photo)
        self.alert_image.image = photo      # Tk keeps no reference of its own

    def _toggle_page(self):
        if not self._alert_row:
            return
        self._whole_page = not self._whole_page
        self._draw_alert()

    def _toggle(self, letter: str):
        self._picked ^= {letter}
        self._paint_letters()

    def _paint_letters(self):
        for lab, b in self.letter_buttons.items():
            on = lab in self._picked
            b.configure(fg_color=('#3B8ED0', '#1F6AA5') if on else ('gray75', 'gray30'),
                        text_color=('white', 'white') if on else ('gray10', 'gray90'))
        if self.res is not None and self._alert()[0] is not None:
            self._paint_review_button()

    def _next_alert(self):
        """After an action, the next alert not yet reviewed."""
        sel = self.v_tree.selection()
        rows = list(self.v_tree.get_children())
        start = rows.index(sel[0]) + 1 if sel and sel[0] in rows else 0
        for iid in rows[start:]:
            if not self.v_tree.set(iid, 'done'):
                self.v_tree.selection_set(iid)
                self.v_tree.see(iid)
                self._show_alert()
                return

    def _review_action(self):
        a, s = self._alert()
        if a is None or self.res is None:
            return
        state = self._review_state()
        if state == 'set':
            answer = ''.join(sorted(self._picked)) or '-'
            note = self._note(self.v_note_entry) or f'Review: {a.reason}'
            if self._edit(lambda: rm.add(self.res, rm.answer_edit(
                    self.res, s.version, s.row, a.field, answer, note)),
                    f'{s.name}, {a.field}: answer set to {answer}.', self.v_note_entry):
                self._next_alert()
            return
        if state not in ('keep', 'unreview'):
            return
        correction = self._correction if state == 'keep' else None
        try:
            alerts.set_reviewed(self.res.outdir, a.id, state == 'keep')
        except OSError as exc:
            self._say(f'Could not save: {exc}', error=True)
            return
        if correction is not None:
            # Back to the scanner's reading: the answer set earlier goes
            self._edit(lambda: rm.delete(self.res, correction['id']),
                       f'{a.field}: back to the answer as read, {self._scanned}.')
        else:
            self._load(self.res)
            self._say('Kept as read.' if state == 'keep' else 'Marked not reviewed.')
        if state == 'keep':
            self._next_alert()

    def _set_student_answer(self):
        s, a = self._student(), self._answer()
        if s is None or a is None:
            return
        answer = self.o_answer_entry.get().strip()
        note = self._note(self.o_note_entry)
        self._edit(lambda: rm.add(self.res, rm.answer_edit(
            self.res, s.version, s.row, a.question, answer, note)),
                   f'{s.name}, {a.question}: answer set to {answer.upper() or "blank"}.',
                   self.o_note_entry)

    def _fill_edits(self):
        self.e_tree.delete(*self.e_tree.get_children())
        self._edits = {}
        unmatched = {msg.split(' ')[2] for msg in self.res.problems}    # 'kind edit <id> …'
        for i, e in enumerate(self.res.edits):
            iid = str(i)
            self._edits[iid] = e
            self.e_tree.insert('', 'end', iid=iid,
                               tags=('flag',) if e['id'] in unmatched else (),
                               values=(rm.describe(self.res, e), e.get('note', ''),
                                       e.get('time', '').replace('T', ' ')))
        self.e_note_entry.delete(0, 'end')
        self._enable((self.save_note_button, self.delete_button), False)

    def _edit_selected(self) -> dict | None:
        sel = self.e_tree.selection()
        return self._edits.get(sel[0]) if sel else None

    def _show_edit(self):
        e = self._edit_selected()
        if e is None:
            return
        self._enable((self.save_note_button, self.delete_button), True)
        self.e_note_entry.delete(0, 'end')
        self.e_note_entry.insert(0, e.get('note', ''))

    def _save_note(self):
        e = self._edit_selected()
        if e is not None:
            self._edit(lambda: rm.set_note(self.res, e['id'], self.e_note_entry.get().strip()),
                       'Note saved.')

    def _delete_edit(self):
        e = self._edit_selected()
        if e is not None:
            self._edit(lambda: rm.delete(self.res, e['id']),
                       f'Deleted: {rm.describe(self.res, e)}.')

    # ── Export ─────────────────────────────────────────────────────────────

    def _export(self):
        """Rewrite the gradebook and Canvas file with every edit in. What
        outputs.write prints goes to the log."""
        if self.res is None:
            return
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            saved = outputs.write(self.res.outdir)
        for line in printed.getvalue().splitlines():
            self.log_fn(line)
        try:
            res = rm.open_folder(self.res.outdir)
        except ValueError as exc:
            self._say(str(exc), error=True)
            return
        self._load(res)
        if not saved:
            self._say('Export failed: a file could not be saved (see the log). Close '
                      'gradebook.xlsx or canvas_upload.csv if they are open, and export again.',
                      error=True)
            return
        done = 'Exported.'
        if any(e['type'] in ('key', 'credit', 'written') for e in res.edits):
            done += (' The marked sheets (marked/, marked.pdf) still show the original key '
                     'and points.')
        self._say(done)
