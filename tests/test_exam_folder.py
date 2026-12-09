'''
The exam folder's shape: where a scan's results go, how they are found
again, the remembered folder, and tidying an old folder into the new shape.

    python -m unittest tests.test_exam_folder -v
'''
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import ai_ocr  # noqa: E402
import exam_folder as ef  # noqa: E402
import init_functions  # noqa: E402
import results_model as rm  # noqa: E402
from test_edits import make_outputs  # noqa: E402

PRACTICAL = ROOT / 'tests' / 'fixtures' / 'practical' / 'practical_test.md'


def touch(path: Path, text: str = 'x') -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def exam(root: Path, name: str = 'Exam_1') -> Path:
    e = root / name
    touch(e / f'{name}.exam.json', json.dumps({'title': name.replace('_', ' ')}))
    for stage in ef.STAGES:
        (e / stage).mkdir()
    return e


def results(folder: Path, title: str = '') -> Path:
    """A results folder as a scan leaves it, its grading record naming the key's title."""
    touch(folder / 'app_data' / 'results_grading.json', json.dumps({'title': title}))
    touch(folder / 'gradebook.xlsx')
    return folder


class Tmp(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='exam_folder_')).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        # Never the user's own settings file
        patch = mock.patch.object(ai_ocr, 'CONFIG_PATH', self.root / 'config.json')
        patch.start()
        self.addCleanup(patch.stop)


class ResultsDirTest(Tmp):
    def test_a_pdf_in_an_exam_gets_its_own_folder_in_4_results(self):
        e = exam(self.root)
        main = touch(e / '3-scans' / 'Exam_1_scans.pdf')
        makeup = touch(e / '3-scans' / 'makeup.pdf')
        self.assertEqual(ef.results_dir([main]), e / '4-results' / 'Exam_1_scans')
        self.assertEqual(ef.results_dir(str(makeup)), e / '4-results' / 'makeup')

    def test_jpgs_in_an_exam_are_named_after_the_first_or_their_folder(self):
        e = exam(self.root)
        late = touch(e / '3-scans' / 'late_sheet.jpg')
        self.assertEqual(ef.results_dir([late]), e / '4-results' / 'late_sheet')
        sub = [touch(e / '3-scans' / 'makeup' / f'p{i}.jpg') for i in range(3)]
        self.assertEqual(ef.results_dir(sub), e / '4-results' / 'makeup')
        self.assertEqual(ef.results_dir(sub[:2]), e / '4-results' / 'p0')

    def test_a_loose_scan_gets_a_folder_in_examscanner_outputs(self):
        pdf = touch(self.root / 'scans' / 'Exam_2.pdf')
        self.assertEqual(ef.results_dir([pdf]),
                         self.root / 'scans' / 'ExamScanner_outputs' / 'Exam_2')
        jpg = touch(self.root / 'stack' / 'scan_001.jpg')
        self.assertEqual(ef.results_dir([jpg]),
                         self.root / 'stack' / 'ExamScanner_outputs' / 'stack')

    def test_an_old_flat_outputs_folder_stays_flat(self):
        pdf = touch(self.root / 'scans' / 'Exam_2.pdf')
        old = results(self.root / 'scans' / 'ExamScanner_outputs')
        self.assertEqual(ef.results_dir([pdf]), old)

    def test_a_scan_named_like_part_of_a_results_folder_is_renamed(self):
        pdf = touch(self.root / 'scans' / 'marked.pdf')
        self.assertEqual(ef.results_dir([pdf]).name, 'marked_scan')

    def test_home_is_the_exam_or_the_folder_holding_the_scans(self):
        e = exam(self.root)
        self.assertEqual(ef.home(e / '4-results' / 'makeup'), e)
        loose = self.root / 'scans' / 'ExamScanner_outputs'
        self.assertEqual(ef.home(loose / 'Exam_2'), self.root / 'scans')
        self.assertEqual(ef.home(loose), self.root / 'scans')

    def test_chosen_jpgs_are_used_exactly(self):
        folder = self.root / '3-scans'
        files = [touch(folder / n) for n in ('b.jpg', 'a.jpg', 'c.jpg')]
        got = init_functions.filenames(str(files[0]), exact_files=files[:2])
        self.assertEqual([Path(f).name for f in got], ['a.jpg', 'b.jpg'])
        everything = init_functions.filenames(str(files[1]))
        self.assertEqual(len(everything), 3)


class FindingResultsTest(Tmp):
    def test_every_way_in_reaches_the_newest_scan(self):
        e = exam(self.root)
        old = results(e / '4-results' / 'Exam_1_scans')
        new = results(e / '4-results' / 'makeup')
        stamp = new / 'app_data' / 'outputs.json'
        touch(stamp, '{}')
        import os
        os.utime(old / 'app_data', (1, 1))
        for way_in in (e, e / '4-results', new):
            self.assertEqual(ef.results_folders(way_in)[0], new if way_in != new else new)
        self.assertEqual(ef.results_folders(e), [new, old])
        self.assertEqual(ef.scans_beside(old), [new, old])

    def test_old_and_loose_folders_still_open(self):
        flat = results(self.root / 'a' / 'ExamScanner_outputs')
        self.assertEqual(ef.results_folders(self.root / 'a'), [flat])
        self.assertEqual(ef.scans_beside(flat), [flat])
        per_scan = results(self.root / 'b' / 'ExamScanner_outputs' / 'Exam_2')
        self.assertEqual(ef.results_folders(self.root / 'b'), [per_scan])

    def test_the_results_tab_opens_a_scan_inside_an_exam_folder(self):
        e = exam(self.root)
        out, _ = make_outputs(e / '4-results' / 'tmp')
        target = e / '4-results' / 'Exam_1_scans'
        out.rename(target)
        (e / '4-results' / 'tmp').rmdir()
        res = rm.open_folder(e)
        self.assertEqual(res.outdir, target)
        self.assertEqual(res.scans, [target])

    def test_why_empty_names_both_folder_names(self):
        with self.assertRaises(ValueError) as cm:
            rm.open_folder(self.root)
        self.assertIn('4-results', str(cm.exception))
        self.assertIn('ExamScanner_outputs', str(cm.exception))


class CurrentFolderTest(Tmp):
    def test_remembers_the_exam_a_file_belongs_to(self):
        e = exam(self.root)
        scan = touch(e / '3-scans' / 'makeup' / 'p1.jpg')
        self.assertEqual(ef.set_current(scan), e)
        self.assertEqual(ef.current(), e)
        self.assertEqual(ef.start_in(ef.KEYS), str(e / '2-keys'))

    def test_an_old_flat_exam_opens_dialogs_on_itself(self):
        e = self.root / 'Exam_1'
        touch(e / 'Exam_1.exam.json', '{}')
        ef.set_current(e)
        self.assertEqual(ef.start_in(ef.SCANS), str(e))

    def test_a_folder_outside_any_exam_is_not_remembered(self):
        self.assertIsNone(ef.set_current(touch(self.root / 'loose' / 'scan.pdf')))
        self.assertIsNone(ef.current())

    def test_roster_is_remembered_and_forgotten(self):
        roster = touch(self.root / 'roster.csv')
        ef.remember_roster(str(roster))
        self.assertEqual(ef.last_roster(), str(roster))
        ef.remember_roster('')
        self.assertEqual(ef.last_roster(), '')

    def test_keys_and_waiting_scans(self):
        e = exam(self.root)
        keys = [touch(e / '2-keys' / f'Exam_1_v{v}_key.csv') for v in 'AB']
        self.assertEqual(ef.keys_in(e), keys)
        done = touch(e / '3-scans' / 'Exam_1_scans.pdf')
        results(e / '4-results' / 'Exam_1_scans')
        waiting = touch(e / '3-scans' / 'makeup.pdf')
        self.assertEqual(ef.waiting_scans(e), [waiting])
        self.assertNotIn(done, ef.waiting_scans(e))


class TidyTest(Tmp):
    def flat_exam(self, parent: Path, name='Exam_1', title='Exam 1') -> Path:
        e = parent / name
        touch(e / f'{name}.exam.json', json.dumps({'title': title}))
        for f in (f'{name}_vA.html', f'{name}_vA.pdf', f'{name}_vA.md', f'{name}_vB.pdf',
                  f'{name}_answer_sheet.pdf', f'{name}_vA_key.csv', f'{name}_vB_key.csv',
                  'images/cell.png'):
            touch(e / f)
        return e

    def test_a_flat_exam_with_its_outputs_beside_it(self):
        e = self.flat_exam(self.root)
        touch(self.root / 'Exam_1_scans.pdf')
        touch(self.root / 'class_roster.csv')
        results(self.root / 'ExamScanner_outputs', 'Exam 1')
        plan = ef.plan_tidy(e)
        self.assertEqual(plan.skipped, [])
        self.assertEqual(ef.apply_tidy(plan), [])
        self.assertTrue((e / '1-print' / 'Exam_1_vA.html').exists())
        self.assertTrue((e / '1-print' / 'images' / 'cell.png').exists())
        self.assertTrue((e / '2-keys' / 'Exam_1_vB_key.csv').exists())
        self.assertTrue((e / '3-scans' / 'Exam_1_scans.pdf').exists())
        self.assertTrue((e / '4-results' / 'Exam_1_scans' / 'gradebook.xlsx').exists())
        self.assertTrue((self.root / 'class_roster.csv').exists())      # never moved
        self.assertFalse(any(e.glob('*.html')))
        self.assertTrue((e / 'Exam_1.exam.json').exists())
        self.assertIn('moved', (e / 'tidy_log.txt').read_text())
        self.assertTrue(ef.plan_tidy(e).empty)                          # done is done

    def test_outputs_of_another_exam_are_left_alone(self):
        e = self.flat_exam(self.root)
        self.flat_exam(self.root, 'Exam_2', 'Exam 2')
        results(self.root / 'ExamScanner_outputs', 'Exam 2')
        plan = ef.plan_tidy(e)
        self.assertFalse(any(s.name == 'ExamScanner_outputs' for s, _ in plan.moves))

    def test_outputs_with_no_title_are_named_not_moved(self):
        e = self.flat_exam(self.root)
        results(self.root / 'ExamScanner_outputs', '')
        plan = ef.plan_tidy(e)
        self.assertFalse(any(s.name == 'ExamScanner_outputs' for s, _ in plan.moves))
        self.assertTrue(any('does not record' in s for s in plan.skipped))

    def test_a_conflict_is_skipped_not_overwritten(self):
        e = self.flat_exam(self.root)
        touch(e / '2-keys' / 'Exam_1_vA_key.csv', 'newer')
        skipped = ef.apply_tidy(ef.plan_tidy(e))
        self.assertTrue(any('Exam_1_vA_key.csv' in s for s in skipped))
        self.assertEqual((e / '2-keys' / 'Exam_1_vA_key.csv').read_text(), 'newer')
        self.assertTrue((e / 'Exam_1_vA_key.csv').exists())

    def test_a_file_that_cannot_move_stops_everything(self):
        e = self.flat_exam(self.root)
        with mock.patch.object(ef, '_movable', return_value=False):
            with self.assertRaises(OSError):
                ef.apply_tidy(ef.plan_tidy(e))
        self.assertTrue((e / 'Exam_1_vA.html').exists())
        self.assertFalse((e / '1-print').exists())

    def test_rerunning_finishes_a_partial_tidy(self):
        e = self.flat_exam(self.root)
        plan = ef.plan_tidy(e)
        src, dst = plan.moves[0]
        dst.parent.mkdir(parents=True)
        src.rename(dst)                       # as if stopped after one move
        self.assertEqual(ef.apply_tidy(ef.plan_tidy(e)), [])
        self.assertFalse(any(e.glob('*_key.csv')))

    def test_an_old_practical_folder(self):
        shutil.copy(PRACTICAL, self.root / 'practical_test.md')
        old = self.root / 'Test_Practical_practical'
        for f in ('Test_Practical_form_AB.pdf', 'Test_Practical_placards.pdf',
                  'Test_Practical_setup_guide.pdf', 'Test_Practical_instructor_key.pdf'):
            touch(old / f)
        plan = ef.plan_tidy(old)
        self.assertEqual(plan.folder, self.root / 'Test_Practical')
        ef.apply_tidy(plan)
        new = self.root / 'Test_Practical'
        self.assertFalse(old.exists())
        self.assertTrue((new / '1-print' / 'Test_Practical_form_AB.pdf').exists())
        self.assertTrue((new / '2-keys' / 'Test_Practical_instructor_key.pdf').exists())
        self.assertTrue((new / '2-keys' / 'Test_Practical_key.md').exists())
        self.assertTrue((new / '3-scans').is_dir())
        self.assertTrue((self.root / 'practical_test.md').exists())     # the source stays

    def test_a_practical_with_no_matching_source_skips_the_key(self):
        old = self.root / 'Lab_9_practical'
        touch(old / 'Lab_9_form_AB.pdf')
        plan = ef.plan_tidy(old)
        self.assertEqual(plan.copies, [])
        self.assertTrue(any('key copy' in s for s in plan.skipped))

    def test_a_flat_loose_outputs_folder_is_nested_under_its_scan(self):
        touch(self.root / 'Quiz_3.pdf')
        out = results(self.root / 'ExamScanner_outputs', 'Quiz 3')
        ef.apply_tidy(ef.plan_tidy(out))
        self.assertTrue((out / 'Quiz_3' / 'gradebook.xlsx').exists())
        self.assertTrue((out / 'Quiz_3' / 'app_data').is_dir())
        self.assertFalse((out / 'app_data').exists())
        self.assertEqual(ef.results_dir([self.root / 'Quiz_3.pdf']), out / 'Quiz_3')

    def test_not_an_exam_folder(self):
        with self.assertRaises(ValueError):
            ef.plan_tidy(self.root)

    def test_the_command_line_moves_nothing_without_yes(self):
        e = self.flat_exam(self.root)
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()) as out:
            ef.main(['tidy', str(e)])
        self.assertIn('Nothing moved', out.getvalue())
        self.assertTrue((e / 'Exam_1_vA.html').exists())


class BuildIntoStagesTest(Tmp):
    def test_a_new_build_uses_stage_folders_and_an_old_one_stays_flat(self):
        from build_tab import stage_dirs
        out = self.root / 'banks'
        self.assertEqual(stage_dirs(out, 'Exam 1'),
                         (out / 'Exam_1' / '1-print', out / 'Exam_1' / '2-keys'))
        touch(out / 'Exam_2' / 'Exam_2_vA_key.csv')
        self.assertEqual(stage_dirs(out, 'Exam 2'), (out / 'Exam_2', out / 'Exam_2'))

    def test_a_replacing_build_finds_old_files_in_either_layout(self):
        from build_tab import previous_build_files
        e = exam(self.root, 'Exam_1')
        staged = [touch(e / '1-print' / 'Exam_1_vA.pdf'), touch(e / '2-keys' / 'Exam_1_vA_key.csv')]
        stray = touch(e / 'Exam_1_vC_key.csv')
        found = previous_build_files(self.root, 'Exam 1')
        for p in staged + [stray, e / 'Exam_1.exam.json']:
            self.assertIn(p, found)
        self.assertNotIn(e / '3-scans', found)

    def test_a_moved_exam_reprints_where_it_is_now(self):
        from exam_config import load_config
        e = self.root / 'moved' / 'Exam_1'
        touch(e / 'Exam_1.exam.json', json.dumps({'title': 'Exam 1',
                                                  'output_folder': '/gone/away'}))
        _, folder = load_config(e / 'Exam_1.exam.json')
        self.assertEqual(folder, self.root / 'moved')
        loose = touch(self.root / 'settings.exam.json',
                      json.dumps({'title': 'Exam 1', 'output_folder': '/kept'}))
        self.assertEqual(load_config(loose)[1], Path('/kept'))


class PracticalStagesTest(Tmp):
    def test_build_writes_stages_and_a_key_copy(self):
        import practical
        import practical_build
        import scan_keys
        shutil.copytree(PRACTICAL.parent, self.root / 'src')
        p = practical.load(self.root / 'src' / PRACTICAL.name)
        out = practical_build.default_outdir(p)
        self.assertEqual(out, self.root / 'src' / 'Test_Practical')
        practical_build.build(p, out, students=0, logo=None)
        self.assertTrue((out / '1-print' / 'Test_Practical_form_AB.pdf').exists())
        self.assertTrue((out / '1-print' / 'Test_Practical_placards.pdf').exists())
        self.assertTrue((out / '2-keys' / 'Test_Practical_instructor_key.pdf').exists())
        self.assertTrue((out / '3-scans').is_dir())
        self.assertEqual(ef.keys_in(out), [out / '2-keys' / 'Test_Practical_key.md'])
        ks = scan_keys.load_keys([str(out / '2-keys' / 'Test_Practical_key.md')])
        self.assertTrue(ks.practical)

    def test_answers_accepted_against_the_copy_reach_the_source(self):
        import keyformat
        import practical
        import practical_build
        shutil.copytree(PRACTICAL.parent, self.root / 'src')
        source = self.root / 'src' / PRACTICAL.name
        p = practical.load(source)
        out = practical_build.default_outdir(p)
        practical_build.build(p, out, logo=None)
        copy = out / '2-keys' / 'Test_Practical_key.md'
        self.assertEqual(practical.source_of(copy), source.resolve())
        self.assertIsNone(practical.source_of(source))
        q = p.questions()[0]
        keyformat.save_key_file(str(copy), {'open_questions': {f'openQ_{q.key}': {
            'full': list(q.full) + ['a spelling accepted while grading'],
            'partial': list(q.partial)}}})
        for f in (copy, source):
            self.assertIn('a spelling accepted while grading',
                          practical.load(f).questions()[0].full, f.name)

    def test_an_old_flat_practical_folder_stays_flat(self):
        import practical
        import practical_build
        p = practical.load(PRACTICAL)
        old = self.root / 'old'
        touch(old / 'Test_Practical_form_AB.pdf')
        practical_build.build(p, old, logo=None)
        self.assertTrue((old / 'Test_Practical_instructor_key.pdf').exists())
        self.assertFalse((old / '1-print').exists())


ROSTER = 'LastName,FirstName,ID\nDoe,Pat,1\nRoe,Sam,2\n'


class RosterForTest(Tmp):
    def test_the_exams_own_roster_wins(self):
        e = exam(self.root)
        touch(self.root / 'roster.csv', ROSTER)
        mine = touch(e / 'section2_roster.csv', ROSTER)
        self.assertEqual(ef.roster_for(e), (mine, ''))

    def test_else_the_one_beside_the_exams(self):
        e = exam(self.root)
        shared = touch(self.root / 'roster.csv', ROSTER)
        self.assertEqual(ef.roster_for(e), (shared, ''))

    def test_a_csv_by_another_name_counts_when_it_reads_as_a_roster(self):
        e = exam(self.root)
        touch(e / 'Exam_1_vA_key.csv', ROSTER)                  # a key, never a roster
        touch(self.root / 'notes.csv', 'a,b\n1,2\n')            # not a roster
        canvas = touch(self.root / '2026-12-01_BIOL206_Grades.csv', ROSTER)
        self.assertEqual(ef.roster_for(e), (canvas, ''))

    def test_two_rosters_leave_the_choice_to_the_user(self):
        e = exam(self.root)
        touch(self.root / 'roster_01.csv', ROSTER)
        touch(self.root / 'roster_02.csv', ROSTER)
        found, note = ef.roster_for(e)
        self.assertIsNone(found)
        self.assertIn('2 rosters', note)

    def test_none_anywhere(self):
        self.assertEqual(ef.roster_for(exam(self.root)), (None, ''))


SOURCE_TEXT = """MC
image: cell.png
1. Which structure is labeled?
*A. the nucleus
B. the membrane

MC
2. A question without a figure.
*A. yes
B. no
"""


class SourceTidyTest(Tmp):
    """An exam built from a source written for it, nested as FinalExam/Final_Exam/:
    the source and its images go into 0-source/, and FinalExam/ becomes the
    exam folder."""

    def built(self, home: Path, title: str = 'Final Exam') -> tuple[Path, Path]:
        from exam_builder import BuildConfig, ExamBuilder
        from exam_config import save_config
        from renderer import safe_name
        src = touch(home / 'BIOL206_Final.txt', SOURCE_TEXT)
        touch(home / 'cell.png')
        touch(home / 'unrelated.png')
        config = BuildConfig(title=title, course='', num_versions=1, shuffle_questions=False,
                             shuffle_answers=False, exact_file=src)
        versions, _ = ExamBuilder().build(config)
        e = home / safe_name(title)
        for stage in ef.STAGES:
            (e / stage).mkdir(parents=True, exist_ok=True)
        touch(e / '1-print' / 'images' / 'cell.png')
        touch(e / ef.TIDY_LOG, 'moved earlier\n')
        save_config(config, home, e / f'{safe_name(title)}.exam.json', versions)
        return e, src

    def test_source_moves_in_and_the_folder_above_becomes_the_exam(self):
        from exam_builder import ExamBuilder
        from exam_config import load_config, load_versions
        home = self.root / 'FinalExam'
        e, src = self.built(home)
        touch(home / 'FullClass' / 'scan.pdf')
        touch(home / '.DS_Store')                       # made by macOS in both folders
        touch(e / '.DS_Store')
        plan = ef.plan_tidy(home)                       # the folder holding it will do
        self.assertEqual(plan.folder, home)
        self.assertEqual(plan.lift, (e, home))
        self.assertIn('Move  FinalExam/BIOL206_Final.txt', plan.describe())
        self.assertTrue(any(w.startswith('FullClass/') for w in plan.skipped))
        self.assertEqual(ef.apply_tidy(plan), [])
        self.assertFalse(e.exists())
        self.assertTrue((home / '0-source' / 'BIOL206_Final.txt').exists())
        self.assertTrue((home / '0-source' / 'cell.png').exists())
        self.assertTrue((home / 'unrelated.png').exists())          # not named by the source
        self.assertTrue((home / 'FullClass' / 'scan.pdf').exists())
        for stage in ef.STAGES:
            self.assertTrue((home / stage).is_dir(), stage)
        log = (home / ef.TIDY_LOG).read_text()
        self.assertTrue(log.startswith('moved earlier'))
        self.assertIn('up into', log)
        # The config now names the source relative to itself and still builds
        cfg = home / 'Final_Exam.exam.json'
        saved = json.loads(cfg.read_text())
        self.assertEqual(saved['exact_file'], '0-source/BIOL206_Final.txt')
        config, folder = load_config(cfg)
        self.assertEqual(config.exact_file, home / '0-source' / 'BIOL206_Final.txt')
        self.assertEqual(folder.resolve(), self.root)
        self.assertEqual(len(ExamBuilder().build(config)[0][0].questions), 2)
        # A reprint finds the images where the source now is
        self.assertEqual(load_versions(cfg)[0].source_folder, home / '0-source')
        # And a build from it writes here, not into a new nested folder
        from build_tab import build_folder
        self.assertEqual(build_folder(str(folder), config.title, config.exact_file), home)
        # Tidying again finds nothing to do
        self.assertTrue(ef.plan_tidy(home).empty)

    def test_no_move_up_when_another_exam_shares_the_folder(self):
        home = self.root / 'exams'
        e, _ = self.built(home)
        exam(home, 'Midterm')
        plan = ef.plan_tidy(e)
        self.assertIsNone(plan.lift)
        self.assertEqual(ef.apply_tidy(plan), [])
        self.assertTrue((e / '0-source' / 'BIOL206_Final.txt').exists())
        self.assertEqual(json.loads((e / 'Final_Exam.exam.json').read_text())['exact_file'],
                         '0-source/BIOL206_Final.txt')

    def test_a_source_two_exams_build_from_stays_put(self):
        home = self.root / 'exams'
        e, src = self.built(home)
        other = home / 'Makeup'
        other.mkdir()
        cfg = json.loads((e / 'Final_Exam.exam.json').read_text())
        cfg['exact_file'] = str(src)
        touch(other / 'Makeup.exam.json', json.dumps(cfg))
        plan = ef.plan_tidy(e)
        self.assertFalse(any(s == src for s, _ in plan.moves))
        self.assertTrue(any('another exam builds from it' in w for w in plan.skipped))

    def test_a_shared_bank_elsewhere_is_left_alone(self):
        e, _ = self.built(self.root / 'FinalExam')
        bank = touch(self.root / 'banks' / 'skin.md', SOURCE_TEXT)
        cfg_path = e / 'Final_Exam.exam.json'
        cfg = json.loads(cfg_path.read_text())
        cfg['exact_file'] = str(bank)
        cfg_path.write_text(json.dumps(cfg))
        plan = ef.plan_tidy(e)
        self.assertIsNone(plan.lift)
        self.assertIsNone(plan.repoint)
        self.assertTrue(plan.empty)


class NewExamTest(Tmp):
    def test_a_new_written_exam_builds_from_its_starter_bank(self):
        from exam_builder import ExamBuilder
        from exam_config import load_config
        e, bank = ef.create(self.root, 'Exam 3')
        self.assertEqual(e, self.root / 'Exam_3')
        for stage in ef.STAGES:
            self.assertTrue((e / stage).is_dir(), stage)
        self.assertEqual(bank, e / '0-source' / 'Exam_3_questions.md')
        self.assertIn('Exam 3', bank.read_text())
        config, folder = load_config(e / 'Exam_3.exam.json')
        self.assertEqual((config.title, config.exact_file, folder), ('Exam 3', bank, self.root))
        versions, warnings = ExamBuilder().build(config)
        self.assertEqual(warnings, [])
        self.assertEqual(len(versions[0].questions), 4)
        # The config names the source relative to itself, and Build writes
        # beside 0-source/ rather than into a folder of its own
        import json
        from build_tab import build_folder, config_file
        saved = json.loads((e / 'Exam_3.exam.json').read_text())
        self.assertEqual(saved['exact_file'], '0-source/Exam_3_questions.md')
        self.assertEqual(build_folder(str(self.root), 'Exam 3', bank), e)
        self.assertEqual(config_file(str(self.root), 'Exam 3', bank), e / 'Exam_3.exam.json')

    def test_a_new_exam_still_builds_after_its_folder_moves(self):
        from exam_builder import ExamBuilder
        from exam_config import load_config, load_versions, save_config
        e, bank = ef.create(self.root, 'Exam 3')
        config, folder = load_config(e / 'Exam_3.exam.json')
        versions, _ = ExamBuilder().build(config)
        save_config(config, folder, e / 'Exam_3.exam.json', versions)
        moved = self.root / 'Spring' / 'Exam_3'
        moved.parent.mkdir()
        e.rename(moved)
        config, folder = load_config(moved / 'Exam_3.exam.json')
        self.assertEqual(config.exact_file, moved / '0-source' / 'Exam_3_questions.md')
        self.assertEqual(folder.resolve(), moved.parent.resolve())
        self.assertTrue(ExamBuilder().build(config)[0])
        # A reprint finds its images where the source now is
        self.assertEqual(load_versions(moved / 'Exam_3.exam.json')[0].source_folder,
                         moved / '0-source')

    def test_a_new_practical_builds_into_its_own_folder(self):
        import practical
        import practical_build
        e, source = ef.create(self.root, 'Lab Practical 2', practical=True)
        p = practical.load(source)
        self.assertEqual(p.title, 'Lab Practical 2')
        self.assertEqual(p.warnings, [])
        self.assertEqual(len(p.stations), 2)
        self.assertEqual(practical_build.default_outdir(p), e)
        practical_build.build(p, e, logo=None)
        self.assertTrue((e / '1-print' / 'Lab_Practical_2_placards.pdf').exists())
        self.assertTrue((e / '2-keys' / 'Lab_Practical_2_key.md').exists())
        self.assertEqual(source, e / '0-source' / 'Lab_Practical_2.md')
        self.assertTrue((e / '0-source' / 'images').is_dir())
        # The key copy names its source relative to itself, so the link that
        # sends accepted answers back survives the folder moving
        key = e / '2-keys' / 'Lab_Practical_2_key.md'
        self.assertIn('Key copy of ../0-source/Lab_Practical_2.md', key.read_text())
        moved = self.root / 'moved'
        e.rename(moved)
        self.assertEqual(practical.source_of(moved / '2-keys' / 'Lab_Practical_2_key.md'),
                         (moved / '0-source' / 'Lab_Practical_2.md').resolve())

    def test_never_into_a_folder_that_holds_something(self):
        touch(self.root / 'Exam_3' / 'notes.txt')
        with self.assertRaises(ValueError):
            ef.create(self.root, 'Exam 3')
        with self.assertRaises(ValueError):
            ef.create(self.root, '  ')


if __name__ == '__main__':
    unittest.main()
