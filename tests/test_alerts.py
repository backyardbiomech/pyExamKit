'''
Alerts for the Results tab's Review view: ALERT.txt parsed into records,
each matched to the student it names, with the page and bubble row to show.

    python -m unittest tests.test_alerts -v
'''
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import alerts  # noqa: E402
import edits  # noqa: E402
import results_model as rm  # noqa: E402
from test_edits import make_outputs  # noqa: E402

CHECK = ('CHECK MARK: scan 2 (BELL, X, ID 2): Q002 bubble B lighter than another mark '
         'in the row; read as erased.')
LINES = [
    CHECK,
    'LIGHT MARKS: scan 3 (COLE, X, ID 3): marks are very light; check this sheet by eye.',
    'ROSTER: scan 1 (AMES, X): ID read as 1-, one digit off the roster.',
    'MISSING VERSION: Student row 6 (ZANE) — no version bubbled — excluded from all results.',
    CHECK,                              # a rescan appends the same line again
]


class AlertsTest(unittest.TestCase):
    def setUp(self):
        self.out, _ = make_outputs(Path(tempfile.mkdtemp()))
        (self.out / alerts.ALERT_TXT).write_text('\n'.join(LINES))

    def tearDown(self):
        shutil.rmtree(self.out.parent)

    def test_lines_parsed(self):
        a = alerts.parse_line(CHECK)
        self.assertEqual((a.kind, a.scan, a.name, a.student_id, a.field, a.label),
                         ('CHECK MARK', 2, 'BELL, X', '2', 'Q002', 'B'))
        self.assertIn('read as erased', a.reason)
        self.assertTrue(a.question)
        light = alerts.parse_line(LINES[1])
        self.assertEqual((light.kind, light.scan, light.student_id), ('LIGHT MARKS', 3, '3'))
        self.assertFalse(light.question)
        roster = alerts.parse_line(LINES[2])
        self.assertEqual((roster.kind, roster.scan, roster.name), ('ROSTER', 1, 'AMES, X'))
        missing = alerts.parse_line(LINES[3])
        self.assertEqual((missing.kind, missing.scan), ('MISSING VERSION', 6))

    def test_no_answer_scanned(self):
        a = alerts.parse_line('Name: AMES,X, Lnumber: 1 had no answer scanned for question Q003')
        self.assertEqual((a.kind, a.name, a.student_id, a.field, a.scan),
                         ('NO ANSWER', 'AMES, X', '1', 'Q003', None))
        self.assertTrue(a.question)

    def test_no_answer_found_through_the_student_and_their_marked_sheet(self):
        (self.out / 'marked' / 'AMES_X_1_007.jpg').write_bytes(b'')
        (self.out / alerts.ALERT_TXT).write_text(
            'Name: AMES,X, Lnumber: 1 had no answer scanned for question Q003')
        res = rm.open_folder(self.out)
        a = alerts.load(self.out)[0]
        self.assertEqual(rm.alert_student(res, a).name, 'AMES, X')
        self.assertEqual(a.scan, 7)                 # from the marked sheet's name

    def test_no_answer_with_a_light_mark_listed_once(self):
        (self.out / alerts.ALERT_TXT).write_text('\n'.join([
            'CHECK MARK: scan 1 (AMES, X, ID 1): Q003 bubble C a light mark just under the '
            'cutoff; read as blank.',
            'Name: AMES,X, Lnumber: 1 had no answer scanned for question Q003',
            'Name: AMES,X, Lnumber: 1 had no answer scanned for question Q002']))
        self.assertEqual([(a.kind, a.field) for a in alerts.load(self.out)],
                         [('CHECK MARK', 'Q003'), ('NO ANSWER', 'Q002')])

    def test_repeated_lines_listed_once(self):
        self.assertEqual(len(alerts.load(self.out)), 4)

    def test_matched_to_the_student_by_id(self):
        res = rm.open_folder(self.out)
        found = {a.kind: rm.alert_student(res, a) for a in alerts.load(self.out)}
        self.assertEqual(found['CHECK MARK'].name, 'BELL, X')
        self.assertEqual(found['LIGHT MARKS'].name, 'COLE, X')
        self.assertIsNone(found['MISSING VERSION'])

    def test_matched_by_the_scans_record_of_rows(self):
        # Scan 2 was graded as version B's row 1 (DART)
        alerts.record(self.out, version='B', rows={'1': 2})
        res = rm.open_folder(self.out)
        a = alerts.parse_line(CHECK.replace('ID 2', 'ID ----'))
        self.assertEqual(rm.alert_student(res, a).name, 'DART, X')

    def test_matched_after_the_student_moved_version(self):
        alerts.record(self.out, version='A', rows={'2': 2})
        edits.save(self.out, [edits.make('version', version='A', row='2', student_id='2',
                                         to='B')])
        res = rm.open_folder(self.out)
        s = rm.alert_student(res, alerts.parse_line(CHECK))
        self.assertEqual((s.version, s.row, s.read_as), ('B', 'A2', 'A'))

    def test_recorded_bubbles_join_the_line(self):
        alerts.record(self.out, [{'scan': 2, 'field': 'Q002', 'label': 'B',
                                  'page': 'aligned_002.jpg',
                                  'bubbles': [['A', 100, 200], ['B', 126, 200]]}])
        a = next(a for a in alerts.load(self.out) if a.question)
        self.assertEqual(a.page, 'aligned_002.jpg')
        self.assertEqual(alerts.bubble_row(a), [('A', 100, 200), ('B', 126, 200)])

    def test_a_new_scan_keeps_the_earlier_alerts_beside_its_edits(self):
        a = alerts.load(self.out)[0]
        alerts.set_reviewed(self.out, a.id)
        alerts.record(self.out, version='A', rows={'1': 1})
        edits.save(self.out, [edits.make('adjust', version='', points=1)])
        when = '20261209-101500'
        kept = alerts.set_aside(self.out, when)
        # What the scan does at its end: the edits go aside under the same time
        import contextlib, io, outputs
        with contextlib.redirect_stdout(io.StringIO()):
            outputs.record(self.out, list(outputs.listed(self.out)), when)
        data = self.out / 'app_data'
        self.assertEqual(sorted(p.name for p in kept),
                         [f'ALERT_replaced_{when}.txt', f'reviewed_replaced_{when}.json'])
        self.assertTrue((data / f'edits_replaced_{when}.json').exists())
        self.assertEqual((data / f'ALERT_replaced_{when}.txt').read_text(), '\n'.join(LINES))
        # The new scan starts with nothing to review
        self.assertEqual(alerts.load(self.out), [])
        self.assertEqual(alerts.reviewed(self.out), set())
        self.assertEqual(alerts.scan_rows(self.out), {})
        self.assertEqual(alerts.set_aside(self.out, when), [])     # nothing left to keep

    def test_reviewed_kept_apart_from_the_edits(self):
        a = alerts.load(self.out)[0]
        alerts.set_reviewed(self.out, a.id)
        self.assertEqual(alerts.reviewed(self.out), {a.id})
        self.assertEqual(edits.load(self.out), [])
        alerts.set_reviewed(self.out, a.id, False)
        self.assertEqual(alerts.reviewed(self.out), set())

    def test_page_of_a_scan_row(self):
        aligned = self.out / 'app_data' / 'aligned'
        aligned.mkdir(parents=True, exist_ok=True)
        for i in (1, 2, 3, 4):
            (aligned / f'aligned_{i:03d}.jpg').write_bytes(b'')
        a = alerts.parse_line(CHECK)
        self.assertEqual(alerts.page_path(self.out, a).name, 'aligned_002.jpg')
        self.assertEqual(alerts.page_path(self.out, a, pps=2).name, 'aligned_003.jpg')
        self.assertEqual(alerts.pages_per_student(self.out, 2), 2)
        self.assertEqual(alerts.pages_per_student(self.out, 3), 1)

    def test_crop_around_the_row_with_the_bubble_in_it(self):
        page = Image.new('L', (1275, 1650), 255)
        row = [(lab, 138 + 26 * i, 638) for i, lab in enumerate('ABCDEF')]
        piece, hit = alerts.crop(page, row, 'C')
        self.assertLess(piece.width, 400)
        self.assertLess(piece.height, 200)
        self.assertEqual(hit, (138 + 52 - (138 - 75), 638 - (638 - 78)))
        self.assertEqual(alerts.crop(page, [], 'C'), (page, None))

    def test_no_answer_on_a_grouped_row_sheet_from_the_recorded_grid(self):
        import sheet_layout
        columns = [[5, 5, 2], [4]]
        alerts.record(self.out, grids={3: {'code': 2, 'columns': columns}})
        a = alerts.parse_line('Name: COLE,X, Lnumber: 3 had no answer scanned for question Q013')
        a.scan = 3
        self.assertEqual(alerts.bubble_row(a, outdir=self.out),
                         list(sheet_layout.keyed_layout(columns).questions['Q013']))
        # Without the record, a grouped-row page gives no row: its grid is in the key
        a.scan = 4
        self.assertEqual(alerts.bubble_row(a, outdir=self.out), [])

    def test_row_found_from_the_page_for_an_older_scan(self):
        import numpy as np
        page = ROOT / 'tests' / 'ExamScanner_outputs' / 'app_data' / 'aligned' / 'aligned_002.jpg'
        if not page.exists():
            self.skipTest('no aligned sample page')
        gray = np.asarray(Image.open(page).convert('L'))
        row = alerts.bubble_row(alerts.parse_line(CHECK), gray)
        self.assertEqual([b[0] for b in row][:5], list('ABCDE'))


if __name__ == '__main__':
    unittest.main()
