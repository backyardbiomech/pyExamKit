'''
A stack scanned against several versions' keys grades the written answers
too, each version against its own key.

The on-screen grader is interactive, so it is replaced by a stand-in that
marks every written answer correct; what is tested is everything around it.

    python -m unittest tests.test_multi_version_written -v
'''
import csv
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fitz
import numpy as np
import pandas as pd
from PIL import Image as PILImage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import keyformat  # noqa: E402
import outputs  # noqa: E402
import scanner  # noqa: E402
import sheet_layout  # noqa: E402
from build_tab import write_answer_sheets  # noqa: E402
from exam_builder import BuildConfig, ExamBuilder  # noqa: E402
from exam_key_writer import save_key  # noqa: E402
from test_bubbles import paint, paint_version  # noqa: E402
import answer_sheet  # noqa: E402


def setUpModule():
    # The renders below stand in for scans the aligner has already corrected
    # for print scale, so the sheets are drawn at full size.
    mock.patch.object(answer_sheet, 'PRINT_SCALE', 1).start()
    unittest.addModuleCleanup(mock.patch.stopall)


BANK = ROOT / 'tests' / 'fixtures' / 'build_migration' / 'input' / 'bank1.txt'


class AllCorrect:
    '''Stands in for openQ.OpenQs: every student's written answers are right.'''
    calls = []

    def __init__(self, image_list, key_file_data=None, pages_per_student=1,
                 output_csv_path='', **_):
        AllCorrect.calls.append((output_csv_path, len(image_list) - 1))
        oq = key_file_data['open_questions']
        self.openQcoords = {k: tuple(v['coords']) for k, v in oq.items()}
        n = (len(image_list) - 1) // pages_per_student
        # Row 0 is the key row, which the real grader fills with 'CC'
        self.openQres = pd.DataFrame({k: ['CC'] * (n + 1) for k in oq}, index=range(n + 1))
        self.acceptable_answers = {k: list(v['full']) for k, v in oq.items()}
        self.partial_credit_answers = {k: [] for k in oq}
        self._transcriptions = {k: {i: ('ok', 1.0) for i in range(1, n + 1)} for k in oq}
        self._q_pages = {k: 1 for k in oq}

    def save_artifacts(self, csv_path, grade_config=None):
        app = outputs.artifact_dir(csv_path)
        app.mkdir(exist_ok=True)
        stem = str(app / Path(csv_path).stem)
        Path(stem + '_openq_answers.json').write_text(json.dumps(self.acceptable_answers))
        Path(stem + '_openq_transcriptions.json').write_text('{}')
        Path(stem + '_openq_gradeconfig.json').write_text(json.dumps(grade_config))


class TestMultiVersionWritten(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp(prefix='mv_written_'))
        config = BuildConfig(title='MV', course='', num_versions=2, shuffle_questions=True,
                             shuffle_answers=True, exact_file=BANK, same_questions=True,
                             default_points=2.0)
        random.seed(8)
        versions, _ = ExamBuilder().build(config)
        crops, _ = write_answer_sheets(versions, cls.out, 'MV')
        cls.keys = {}
        for v in versions:
            path = cls.out / f'MV_v{v.version_letter}_key.csv'
            save_key(v, path, 2.0, open_coords=crops[v.version_letter])
            cls.keys[v.version_letter] = str(path)
        sheet = next(cls.out.glob('*_answer_sheet.pdf'))
        pix = fitz.open(sheet)[0].get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csRGB)
        blank = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)

        # Two students per version, every bubble answered correctly
        pages, cls.expected = [], {}
        scans = cls.out / 'scans'
        scans.mkdir()
        for letter in ('A', 'B', 'A', 'B'):
            kd = keyformat.load_key_file(cls.keys[letter])
            grid = sheet_layout.keyed_layout(
                sheet_layout.parse_columns(kd['metadata']['sheet_rows']))
            img = blank.copy()
            for qk, ans in kd['bubble_answers'].items():
                if ans != 'ignore':
                    for a in ans:
                        paint(img, grid, qk, a, 90)
            paint_version(img, grid, letter, 90)
            for c, d in enumerate(f'{12345670 + len(pages) + 1}', 1):
                paint(img, grid, f'ID{c:02d}', d, 90)
            pages.append(PILImage.fromarray(img))
            cls.expected[letter] = sum(kd['point_values'].values())
        pages[0].save(scans / 'stack.pdf', save_all=True, append_images=pages[1:],
                      resolution=144)
        n = max(keyformat.load_key_file(k)['metadata']['num_questions']
                for k in cls.keys.values())
        AllCorrect.calls = []
        with mock.patch.object(scanner, 'OpenQs', AllCorrect):
            scanner.Scanner(str(scans / 'stack.pdf'), n, True, True, True, '', 0.35, 1, 1,
                            version_key_paths=cls.keys)
        cls.results = scans / 'ExamScanner_outputs' / 'stack'      # one folder per scan

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def version_df(self, letter):
        df = pd.read_csv(self.results / 'app_data' / f'results_version{letter}.csv', dtype=object)
        return df.set_index('index')

    def test_every_sheets_grid_recorded_for_the_review_view(self):
        import alerts
        rows = {scan for v in alerts.scan_rows(self.results).values() for scan in v.values()}
        grids = json.loads((self.results / 'app_data' / alerts.ALERTS_JSON).read_text())['grids']
        self.assertTrue(rows)
        self.assertEqual({int(k) for k in grids} & rows, rows)

    def test_each_version_graded_against_its_own_key(self):
        self.assertEqual(sorted(p for p, _ in AllCorrect.calls),
                         sorted(str(self.results / 'app_data' / f'results_version{v}.csv')
                                for v in 'AB'))
        self.assertTrue(all(n == 2 for _, n in AllCorrect.calls))

    def test_written_points_count_toward_the_score(self):
        for letter in 'AB':
            df = self.version_df(letter)
            open_cols = [c for c in df.columns if c.startswith('openQ_')]
            self.assertTrue(open_cols, 'no written grades joined')
            for row in ('1', '2'):
                self.assertTrue(all(df.loc[row, c].startswith('CC') for c in open_cols))
                self.assertAlmostEqual(float(df.loc[row, 'partialscore']),
                                       self.expected[letter], places=2)

    def test_one_set_of_outputs_for_every_version(self):
        top = sorted(p.name for p in self.results.iterdir())
        self.assertEqual(top, ['ALERT.txt', 'app_data', 'canvas_upload.csv', 'gradebook.xlsx',
                               'marked', 'marked.pdf'][0 if 'ALERT.txt' in top else 1:])
        self.assertEqual(len(list((self.results / 'marked').glob('*.jpg'))), 4)

    def test_canvas_file_uploads_as_is(self):
        rows = list(csv.reader((self.results / 'canvas_upload.csv').open()))
        header = rows[0]
        self.assertEqual(header, ['Student', 'ID', 'SIS User ID', 'SIS Login ID', 'Section', 'MV'])
        # What Canvas's importer checks before it reads anything else
        self.assertGreater(len(header), 3)
        self.assertIn('Student', header[0])
        self.assertIn('ID', header[1])
        self.assertIn('Section', header[4])
        self.assertEqual(rows[1][:5], ['    Points Possible', '', '', '', ''])
        self.assertAlmostEqual(float(rows[1][5]), self.expected['A'])
        body = rows[2:]
        self.assertEqual(len(body), 4)
        for row in body:
            self.assertEqual(len(row), 6)
            self.assertRegex(row[2], r'^L\d{8}$')
            self.assertGreater(float(row[5]), 0)

    def test_canvas_file_loads_back_as_a_roster(self):
        import roster
        r, _ = roster.load_roster(self.results / 'canvas_upload.csv')
        self.assertEqual(len(r), 4)

    def test_gradebook_tabs(self):
        import openpyxl
        wb = openpyxl.load_workbook(self.results / 'gradebook.xlsx')
        self.assertEqual(wb.sheetnames, ['Exam stats', 'Version A', 'Version B', 'By question',
                                         'Item analysis', 'Canvas scores'])
        stats = wb['Exam stats']
        self.assertEqual([c.value for c in stats[3]][:4], ['Adjustment', 'All students', 'Version A',
                                                       'Version B'])
        self.assertEqual([c.value for c in stats[outputs.ADJUST_ROW]][:4], ['Points added', 0, 0, 0])
        self.assertEqual([c.value for c in stats[7]][:7],
                         ['Scores', 'All students', 'Adjusted', 'Version A', 'Adjusted',
                          'Version B', 'Adjusted'])
        self.assertEqual(len(stats._charts), 1)
        labels = [stats.cell(row=r, column=1).value for r in range(1, stats.max_row + 1)]
        self.assertIn("Reliability (Cronbach's alpha)", labels)
        self.assertEqual(labels[labels.index('Grade') + 1:labels.index('Total')],
                         [b[0] for b in outputs.BANDS])
        for name in ('Version A', 'Version B', 'By question'):
            ws = wb[name]
            labels = [ws.cell(row=r, column=1).value for r in range(ws.max_row - 2, ws.max_row + 1)]
            self.assertEqual(labels, ['Mean', 'Median', 'Discrimination index'], name)
            # the question text sits under the headers, which it leaves alone
            self.assertEqual(ws.cell(row=2, column=1).value, 'Question', name)
            self.assertTrue(str(ws.cell(row=1, column=5).value).startswith(('Q0', 'bank1')), name)
            self.assertTrue(any(c.value for c in ws[2][4:]), name)
        # each student's adjusted total is their total plus the class's and
        # their version's adjustment
        for name, cell in (('Version A', '$C$4'), ('Version B', '$D$4')):
            ws = wb[name]
            header = [c.value for c in ws[1]]
            self.assertEqual(header[-2:], ['Total', 'Adjusted'], name)
            total = ws.cell(row=4, column=len(header) - 1).coordinate
            self.assertEqual(ws.cell(row=4, column=len(header)).value,
                             f"={total}+N('Exam stats'!$B$4)+N('Exam stats'!{cell})", name)

    def test_canvas_scores_tab_matches_the_canvas_file(self):
        import openpyxl
        ws = openpyxl.load_workbook(self.results / 'gradebook.xlsx')['Canvas scores']
        rows = list(csv.reader((self.results / 'canvas_upload.csv').open()))
        self.assertEqual([c.value for c in ws[1]][:6], rows[0])
        self.assertEqual(ws.max_row, len(rows))
        for i, row in enumerate(rows[2:], 3):
            self.assertEqual([ws.cell(row=i, column=c).value or '' for c in range(1, 6)], row[:5])
            self.assertTrue(str(ws.cell(row=i, column=6).value).startswith("=ROUND('Version "))

    def test_versions_combined_by_bank_question(self):
        graded = [outputs.load(p) for p in outputs.listed(self.results)]
        t = outputs.item_table(graded)
        self.assertTrue(t.by_source)
        for it in t.items:
            # every question sat once on each version, answered by all four
            self.assertEqual(sorted(w[0] for w in it.where), ['A', 'B'], it.label)
            self.assertEqual(len(it.responses), 4, it.label)
            # and every student chose the key, in the bank's letters
            if not it.written:
                self.assertEqual({a for *_, a in it.responses}, {it.key}, it.label)


if __name__ == '__main__':
    unittest.main()
