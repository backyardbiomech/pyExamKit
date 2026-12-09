'''
What the Results tab shows, from an outputs folder with its edits applied.
The fixture is test_edits's two-version quiz:

    Version A (key A B C): AMES 3, BELL 2, COLE 0
    Version B (key C A B): DART 3, EGAN 2           each out of 3

    python -m unittest tests.test_results_model -v
'''
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import edits  # noqa: E402
import outputs  # noqa: E402
import results_model as rm  # noqa: E402
from test_edits import make_outputs  # noqa: E402


class ResultsModelTest(unittest.TestCase):
    def setUp(self):
        self.out, self.csvs = make_outputs(Path(tempfile.mkdtemp()))

    def tearDown(self):
        shutil.rmtree(self.out.parent)

    def results(self, *made):
        edits.save(self.out, list(made))
        return rm.open_folder(self.out)

    def test_summary_columns_before_and_after(self):
        cols = rm.columns(self.results(edits.make('adjust', version='', points=1),
                                       edits.make('adjust', version='A', points=1)))
        self.assertEqual([c.label for c in cols], ['All students', 'Version A', 'Version B'])
        everyone, a, b = cols
        self.assertEqual((everyone.before['n'], everyone.before['mean']), (5, 2.0))
        # A gets 2 points, B gets 1: (5 + 4 + 2 + 4 + 3) / 5
        self.assertEqual(everyone.after['mean'], 3.6)
        self.assertEqual((a.after['highest'], b.after['highest']), (5, 4))
        self.assertEqual(everyone.possible, 3)

    def test_grade_counts(self):
        before, after = rm.grade_counts(self.results(edits.make('adjust', version='', points=1)))
        # 3/3 twice is an A, 2/3 (66.7%) twice a D, 0 a low F
        self.assertEqual({k: v for k, v in before.items() if v}, {'A': 2, 'D': 2, 'Low F': 1})
        # +1: four at or above 100%, and 1/3 still a low F
        self.assertEqual({k: v for k, v in after.items() if v}, {'A': 4, 'Low F': 1})

    def test_questions_matched_across_versions(self):
        qs = {q.label: q for q in rm.questions(self.results())}
        self.assertEqual(sorted(qs), ['bank.md#1', 'bank.md#2', 'bank.md#3'])
        q = qs['bank.md#2']
        self.assertEqual((q.where, q.key, q.n), ('A2, B3', 'B', 5))
        self.assertEqual(q.counts, {'B': 2, 'C': 3})
        self.assertAlmostEqual(q.mean, 0.4)

    def test_questions_follow_a_key_edit(self):
        res = self.results(edits.make('key', version='A', question='Q002', keys=['C'], also=True),
                           edits.make('key', version='B', question='Q003', keys=['C'], also=True))
        q = next(q for q in rm.questions(res) if q.label == 'bank.md#2')
        self.assertEqual((q.key, q.mean), ('B or C', 1.0))

    def test_students_sorted_by_name(self):
        res = self.results(edits.make('adjust', version='B', points=2))
        rows = rm.students(res)
        self.assertEqual([s.name for s in rows],
                         ['AMES, X', 'BELL, X', 'COLE, X', 'DART, X', 'EGAN, X'])
        dart = rows[3]
        self.assertEqual((dart.version, dart.total, dart.adjusted), ('B', 3, 5))

    def test_one_students_answers(self):
        res = self.results(edits.make('credit', version='A', question='Q001', action='drop'))
        cole = rm.answers(res, 'A', '3')
        self.assertEqual([(a.question, a.answer, a.key, a.earned, a.possible) for a in cole],
                         [('Q001', 'B', 'A', 0, None), ('Q002', 'C', 'B', 0, 1),
                          ('Q003', 'D', 'C', 0, 1)])

    def test_marked_pages_by_name_and_id(self):
        for name in ('AMES_X_1_001.jpg', 'AMES_X_1_002_p2.jpg', 'BELL_X_2_002.jpg'):
            (self.out / 'marked' / name).write_bytes(b'')
        res = self.results()
        self.assertEqual([p.name for p in rm.marked_pages(res, 'A', '1')],
                         ['AMES_X_1_001.jpg', 'AMES_X_1_002_p2.jpg'])

    def test_problems_and_legacy_reported(self):
        res = self.results(edits.make('key', version='C', question='Q001', keys=['A']))
        self.assertEqual(len(res.problems), 1)
        self.assertFalse(res.legacy)
        rec_path = outputs.grading_json(self.csvs[0])
        rec = json.loads(rec_path.read_text())
        del rec['settings']
        rec_path.write_text(json.dumps(rec))
        self.assertTrue(rm.open_folder(self.out).legacy)

    def _record_choices(self, csv_path, choices: dict, options: dict) -> None:
        """Give one version's grading record the shuffle order and the choice
        text that a key from Build Exam carries."""
        rec_path = outputs.grading_json(csv_path)
        rec = json.loads(rec_path.read_text())
        rec['choices'], rec['options'] = choices, options
        rec_path.write_text(json.dumps(rec))

    def test_a_question_names_its_choices(self):
        """With the choice text recorded, the Questions view gives the key and
        each choice as the words the exam file had, in the bank's letters."""
        self._record_choices(self.csvs[0], {'Q001': 'CADB'},
                             {'Q001': ['the T tubule', 'the sarcolemma',
                                       'the sarcoplasmic reticulum', 'the myofibril']})
        q = next(q for q in rm.questions(rm.open_folder(self.out))
                 if q.label == 'bank.md#1')
        # Version A printed the bank's C first, so its key A is the bank's C
        self.assertEqual(q.key, 'C')
        self.assertEqual(q.labeled_key, 'C — the sarcoplasmic reticulum')
        self.assertEqual(q.choice_text('A'), 'the T tubule')
        self.assertEqual(q.labeled('AC'), 'A — the T tubule; C — the sarcoplasmic reticulum')

    def test_a_question_without_recorded_choices_stays_lettered(self):
        q = next(q for q in rm.questions(rm.open_folder(self.out)) if q.label == 'bank.md#1')
        self.assertEqual(q.options, [])
        self.assertEqual(q.labeled_key, q.key)

    def test_a_students_answer_names_the_choice_their_sheet_printed(self):
        self._record_choices(self.csvs[0], {'Q001': 'CADB'},
                             {'Q001': ['the T tubule', 'the sarcolemma',
                                       'the sarcoplasmic reticulum', 'the myofibril']})
        res = rm.open_folder(self.out)
        cole = next(s for s in rm.students(res) if s.name.startswith('COLE'))
        a = next(a for a in rm.answers(res, cole.version, cole.row) if a.question == 'Q001')
        # COLE bubbled B on a sheet whose B is the bank's A
        self.assertEqual(a.answer, 'B')
        self.assertEqual(a.answer_text, 'B — the T tubule')
        self.assertEqual(a.key_text, 'A — the sarcoplasmic reticulum')

    def test_the_folder_holding_the_outputs_opens_them(self):
        self.assertEqual(rm.open_folder(self.out.parent).outdir, self.out)

    def test_an_empty_folder_says_what_it_looked_for(self):
        empty = self.out.parent / 'empty'
        empty.mkdir()
        with self.assertRaises(ValueError) as said:
            rm.open_folder(empty)
        self.assertIn('no app_data folder', str(said.exception))
        # The scan's results gone, the gradebook still there
        (self.out / outputs.GRADEBOOK).write_bytes(b'')
        for p in self.csvs:
            p.unlink()
        with self.assertRaises(ValueError) as said:
            rm.open_folder(self.out)
        msg = str(said.exception)
        self.assertIn('names results_versionA.csv, results_versionB.csv', msg)
        self.assertIn('gradebook.xlsx is there', msg)
        (outputs.app_data(self.out) / outputs.MANIFEST).unlink()
        with self.assertRaises(ValueError) as said:
            rm.open_folder(self.out)
        self.assertIn('looked for app_data/results.csv', str(said.exception))

    # ── Making edits ──────────────────────────────────────────────────────

    def question(self, res, label):
        return next(q for q in rm.questions(res) if q.label == label)

    def test_adjustments_replace_and_clear(self):
        res = rm.set_adjustments(self.results(), {'': 1, 'A': 0, 'B': 2}, note='curve')
        self.assertEqual(res.adjust, {'': 1, 'B': 2})
        self.assertTrue(res.unexported)
        res = rm.set_adjustments(res, {'': 1, 'A': 0, 'B': 0})
        self.assertEqual(res.adjust, {'': 1})
        self.assertEqual([(e['version'], e['note']) for e in res.edits], [('', 'curve')])

    def test_key_change_by_bank_question(self):
        res = self.results()
        q = self.question(res, 'bank.md#2')
        e = rm.key_edit(res, q, rm.parse_keys('c'), also=True, note='two right answers')
        self.assertEqual((e['source'], e['keys'], e['also']), ('bank.md#2', ['C'], True))
        res = rm.add(res, e)
        self.assertEqual(self.question(res, 'bank.md#2').mean, 1.0)
        # Changing the key outright makes the also-accept moot
        res = rm.add(res, rm.key_edit(res, q, ['C'], also=False))
        self.assertEqual(len(res.edits), 1)
        self.assertEqual(self.question(res, 'bank.md#2').key, 'C')
        self.assertEqual(rm.describe(res, res.edits[0]), 'bank.md#2: key changed to C')

    def test_parse_keys(self):
        self.assertEqual(rm.parse_keys(' c, d or ca '), ['C', 'D', 'AC'])
        for bad in ('', '1', 'C;D'):
            with self.assertRaises(ValueError):
                rm.parse_keys(bad)

    def test_credit_actions(self):
        res = self.results()
        q = self.question(res, 'bank.md#3')
        res = rm.add(res, rm.credit_edit(res, q, 'points', 2))
        res = rm.add(res, rm.credit_edit(res, q, 'points', 4))
        self.assertEqual(len(res.edits), 1)
        self.assertEqual(self.question(res, 'bank.md#3').points, 4)
        self.assertEqual(rm.describe(res, res.edits[0]), 'bank.md#3: worth 4 points')
        res = rm.add(res, rm.credit_edit(res, q, 'drop'))
        self.assertNotIn('bank.md#3', [q.label for q in rm.questions(res)])
        res = rm.delete(res, [e['id'] for e in res.edits])
        self.assertEqual(res.edits, [])
        with self.assertRaises(ValueError):
            rm.credit_edit(res, q, 'points', -1)

    def test_override_one_cell(self):
        res = self.results()
        res = rm.add(res, rm.override_edit(res, 'A', '3', 'Q002', 0.5, note='argued well'))
        res = rm.add(res, rm.override_edit(res, 'A', '3', 'Q002', 1))
        self.assertEqual(len(res.edits), 1)
        self.assertEqual(res.edits[0]['student_id'], '3')
        cole = {a.question: a for a in rm.answers(res, 'A', '3')}
        self.assertEqual((cole['Q002'].earned, cole['Q002'].overridden), (1, True))
        self.assertFalse(cole['Q001'].overridden)
        self.assertEqual(rm.describe(res, res.edits[0]), 'COLE, X, Version A Q002: 1 point')
        self.assertEqual(len(rm.overrides_on(res, self.question(res, 'bank.md#2'))), 1)
        res = rm.set_note(res, res.edits[0]['id'], 'checked the sheet')
        self.assertEqual(res.edits[0]['note'], 'checked the sheet')

    def test_answer_corrected_by_hand(self):
        res = self.results()
        res = rm.add(res, rm.answer_edit(res, 'A', '2', 'Q002', 'b', note='erasure misread'))
        res = rm.add(res, rm.answer_edit(res, 'A', '2', 'Q002', 'B'))
        self.assertEqual(len(res.edits), 1)
        self.assertEqual(res.edits[0]['was'], 'C')
        bell = {a.question: a for a in rm.answers(res, 'A', '2')}
        self.assertEqual((bell['Q002'].answer, bell['Q002'].earned, bell['Q002'].corrected),
                         ('B', 1, True))
        self.assertFalse(bell['Q001'].corrected)
        self.assertEqual(rm.describe(res, res.edits[0]),
                         'BELL, X, Version A Q002: answer B (read as C)')
        # Deleting it brings back what the scanner read
        res = rm.delete(res, res.edits[0]['id'])
        self.assertEqual({a.question: a.answer for a in rm.answers(res, 'A', '2')}['Q002'], 'C')

    def test_answer_must_be_letters_the_question_has(self):
        res = self.results()
        for bad in ('3', 'Z'):
            with self.assertRaises(ValueError):
                rm.answer_edit(res, 'A', '2', 'Q002', bad)
        self.assertEqual(rm.answer_edit(res, 'A', '2', 'Q002', '')['answer'], '-')

    def test_answer_for_a_moved_student_aims_where_they_were_scanned(self):
        res = self.results()
        ames = self.student(res, 'AMES')
        res = rm.add(res, rm.version_edit(res, ames, 'B'))
        ames = self.student(res, 'AMES')
        e = rm.answer_edit(res, ames.version, ames.row, 'Q001', 'C')
        self.assertEqual((e['version'], e['row'], e['student_id']), ('A', '1', '1'))
        res = rm.add(res, e)
        self.assertEqual(res.problems, [])
        moved = {a.question: a for a in rm.answers(res, 'B', 'A1')}
        self.assertEqual((moved['Q001'].answer, moved['Q001'].earned, moved['Q001'].corrected),
                         ('C', 1, True))

    def test_written_keys_are_not_changed_here(self):
        res = self.results()
        q = self.question(res, 'bank.md#1')
        q.written = True
        with self.assertRaises(ValueError):
            rm.key_edit(res, q, ['A'], also=False)

    # ── a student who bubbled the wrong version ────────────────────────────

    def student(self, res, last):
        return next(s for s in rm.students(res) if s.name.startswith(last))

    def test_version_edit_moves_a_student_and_everything_counts_them_there(self):
        res = self.results()
        ames = self.student(res, 'AMES')
        self.assertEqual((ames.version, ames.row, ames.total, ames.read_as), ('A', '1', 3, ''))
        # An override made first still applies once they have moved
        res = rm.add(res, rm.override_edit(res, 'A', '1', 'Q002', 0.5))
        res = rm.add(res, rm.version_edit(res, ames, 'B', note='bubbled A on a B sheet'))
        ames = self.student(res, 'AMES')
        # Scored on version B's key (C A B), with the override on top
        self.assertEqual((ames.version, ames.row, ames.read_as), ('B', 'A1', 'A'))
        self.assertEqual((ames.total, ames.possible), (0.5, 3))
        self.assertEqual(sorted(s.row for s in rm.students(res) if s.version == 'B'),
                         ['1', '2', 'A1'])
        self.assertEqual([a.earned for a in rm.answers(res, 'B', 'A1')], [0, 0.5, 0])
        self.assertTrue(rm.answers(res, 'B', 'A1')[1].overridden)
        # Item analysis counts five students, three of them on version B
        self.assertEqual({q.n for q in rm.questions(res)}, {5})
        cols = {c.label: c for c in rm.columns(res)}
        self.assertEqual((cols['Version A'].before['n'], cols['Version B'].before['n']), (2, 3))
        self.assertEqual(rm.describe(res, res.edits[-1]),
                         'AMES, X: version A scored as version B')
        self.assertEqual(res.problems, [])

    def test_deleting_the_version_edit_puts_them_back_as_scanned(self):
        was = self.results()
        res = rm.add(was, rm.version_edit(was, self.student(was, 'AMES'), 'B'))
        res = rm.delete(res, [e['id'] for e in res.edits])
        self.assertEqual(rm.students(res), rm.students(was))
        self.assertEqual(self.student(res, 'AMES').total, 3)

    def test_a_later_move_replaces_the_earlier_one(self):
        res = self.results()
        res = rm.add(res, rm.version_edit(res, self.student(res, 'AMES'), 'B'))
        # Asked from where they now are; the edit still aims at where they were read
        res = rm.add(res, rm.version_edit(res, self.student(res, 'AMES'), 'A'))
        self.assertEqual(res.edits, [])
        self.assertEqual(self.student(res, 'AMES').version, 'A')
        res = rm.add(res, rm.version_edit(res, self.student(res, 'AMES'), 'B'))
        res = rm.add(res, rm.version_edit(res, self.student(res, 'COLE'), 'B'))
        self.assertEqual(len(res.edits), 2)

    def test_a_bad_target_version_is_refused(self):
        res = self.results()
        ames = self.student(res, 'AMES')
        with self.assertRaisesRegex(ValueError, 'no version C'):
            rm.version_edit(res, ames, 'C')
        with self.assertRaisesRegex(ValueError, 'already scored as version A'):
            rm.version_edit(res, ames, 'A')


if __name__ == '__main__':
    unittest.main()
