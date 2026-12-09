'''
Clicking a Results table heading sorts numbers high to low first, text A to
Z, a second click flips it, percentages sort as numbers, blanks stay last,
and a refill (as after every edit) keeps the sort.

    python -m unittest tests.test_results_sort -v
'''
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class _Sorter:
    """Just the sorting methods of the tab, without building the whole tab."""
    from results_tab import ResultsUI
    _sort_value = staticmethod(ResultsUI._sort_value)
    _sort = ResultsUI._sort
    _apply_sort = ResultsUI._apply_sort
    del ResultsUI


class ResultsSortTest(unittest.TestCase):
    def setUp(self):
        try:
            import tkinter as tk
            from tkinter import ttk
            self.root = tk.Tk()
        except Exception:
            self.skipTest('no display for Tk')
        self.tree = ttk.Treeview(self.root, columns=('name', 'pct'), show='headings')
        self.tree.heading('name', text='Student')
        self.tree.heading('pct', text='%')
        self.rows = [('Bo', '9.5%'), ('Al', '100.0%'), ('Cy', ''), ('Di', '45.0%')]
        self.fill()
        self.s = _Sorter()

    def tearDown(self):
        self.root.destroy()

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            self.tree.insert('', 'end', iid=str(i), values=r)

    def column(self, col):
        return [self.tree.set(i, col) for i in self.tree.get_children()]

    def test_percent_high_to_low_then_flips(self):
        self.s._sort(self.tree, 'pct')
        self.assertEqual(self.column('pct'), ['100.0%', '45.0%', '9.5%', ''])
        self.assertTrue(self.tree.heading('pct', 'text').endswith('▼'))
        self.s._sort(self.tree, 'pct')
        self.assertEqual(self.column('pct'), ['9.5%', '45.0%', '100.0%', ''])
        self.s._sort(self.tree, 'pct')
        self.assertEqual(self.column('pct'), ['100.0%', '45.0%', '9.5%', ''])

    def test_text_a_to_z_and_one_arrow(self):
        self.s._sort(self.tree, 'pct')
        self.s._sort(self.tree, 'name')
        self.assertEqual(self.column('name'), ['Al', 'Bo', 'Cy', 'Di'])
        self.assertEqual(self.tree.heading('pct', 'text'), '%')
        self.assertEqual(self.tree.heading('name', 'text'), 'Student ▲')

    def test_refill_keeps_the_sort(self):
        self.s._sort(self.tree, 'pct')
        self.fill()
        self.s._apply_sort(self.tree)
        self.assertEqual(self.column('pct'), ['100.0%', '45.0%', '9.5%', ''])


if __name__ == '__main__':
    unittest.main()
