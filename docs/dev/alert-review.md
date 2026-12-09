# Reviewing alerts in the Results tab

Planned and built 2026-12-09, while grading a final; see "As built" at the end. The scanner writes every mark it could not call confidently to `ALERT.txt` (a `CHECK MARK` line such as "Q012 bubble B lighter than another mark in the row; read as erased"), but nothing in the app reads that file back. To act on one, the instructor opens the text file, finds the student's marked page, judges the bubble by eye, and then can only set points by hand (an override), which records the judgment as a score rather than as what the student marked. A later key change then does not reach that student.

## What it adds

A **Review** view in the Results tab, beside Students. On the left, the alerts as a table (kind, student, question or field, what the reader decided, and whether it has been reviewed). Selecting one shows, on the right, the scanned image cropped to that question's bubble row with a little of the rows above and below, the flagged bubble circled, and the answer as read. Below the image, a toggle button for each letter, preset to the answer as read, and one action button whose label follows the letters: **Keep as read** while they match the scanner's reading (marks the alert reviewed, and deletes any answer edit on that cell), **Set answer** once they differ (records the answer the instructor sees), **Answer set** (disabled) when they match an answer already set, and **Not reviewed** on a reviewed alert with nothing changed. Two separate buttons were built first and merged the same day: **Set answer** with unchanged letters saved a no-op edit (`answer C (read as C)`) that cluttered the Edits list and made the export look out of date, so which action was wanted always followed from whether the letters had changed. Alerts that are not about a question row (light marks on a whole sheet, ID or name bubbles, roster matches, a missing version) are listed too and show the whole page, with no answer to set.

## The answer edit

A new edit type in `edits.py`, `answer`: version, row (the results row), student_id (checked against the row, as override does), question, and answer, in the letters of the student's own version, as the Students view shows them. It is applied first, before written, version, key, credit, and override, so it moves with a student whose version is changed, and every later edit scores the corrected answer. Applying it writes the answer into the student's cell and rescores that one cell with the existing `_rescore`. It appears in the Edits list as `COLE, X, Version A Q012: answer B (was -)`, and deleting it restores the scanner's reading. An override on the same cell still wins, as it does over a key change.

The Students view gets the same action, since a misread can be spotted there without an alert: selecting an answer offers the letter toggles beside the points entry.

## Where each alert's student and image come from

Two cases, because the final being graded now was scanned before this exists.

**Folders scanned from now on.** The scanner also writes `app_data/alerts.json`: one record per alert with its kind, scan row, the version and results row the student was graded in, the field, the bubble, the reason, and the bubble row's rectangle on the aligned page. The scanner has all of these when it grades each version (`_scan_rows` maps results rows to scan rows, and the layout of each read gives the rectangles).

**Folders scanned before.** The tab parses `ALERT.txt`. A `CHECK MARK` line names the scan row and the student's name and ID; the student is matched in the results by ID, then by name. The page is `app_data/aligned/aligned_NNN.jpg` for the scan row's first page. The question's rectangle is found by detecting the sheet's layout from that image (`sheet_layout.detect_layout`), which works for the classic and generated sheets. A sheet whose rows were grouped by question for one exam needs its key's grid; when that cannot be rebuilt, the whole page is shown instead of a crop.

## Reviewed state

Which alerts have been reviewed is kept in `app_data/reviewed.json`, not in `edits.json`: marking an alert reviewed changes no score, so it should not make the gradebook out of date or fill the Edits list. An alert with an answer edit on its cell counts as reviewed.

## Not in this change

Correcting an ID or name from the Review view (the alert shows the page; the fix stays a rescan or the roster). Re-marking `marked.pdf` after an edit, which is already listed as phase 4 of `results-tab.md`.

## Steps

1. The `answer` edit in `edits.py`, `results_model.py` (make, describe), with tests beside `tests/test_edits.py`.
2. Alerts as records: `alerts.json` written at scan time, and an `ALERT.txt` parser for older folders, both returning the same records; tests with the demo data's alert lines.
3. The crop: rectangle from the record or from layout detection, image cut and scaled with Pillow, shown with `ImageTk`.
4. The Review view and the letter toggles on Students.
5. User docs: `docs/results.md`.

## As built (2026-12-09)

`alerts.py` holds the records, the `ALERT.txt` parser, `alerts.json`, `reviewed.json`, and the crop; `results_model.alert_student` matches an alert to a student (the scan's row record, then a unique ID, then the scan row itself on a single-version scan, then the name with bubbled dashes ignored). The list is always `ALERT.txt`, deduplicated (a line repeated within one scan is listed once). `alerts.json` only adds geometry and the row map.

The Students view got a typed **Answer** box rather than letter toggles, which the narrow right column had no room for beside the points row. The Review view's picture is capped at 150 px tall close up and 330 px for the whole page, with its controls packed from the bottom, so the window's smallest size keeps every control visible (`tests/test_results_tab.py` checks this).

A moved student's answer edit aims at the row they were scanned in (`answer_edit` resolves it), since answer edits apply before version edits. A written question has no answer to set; its readings change on the Written view.

The first build recorded only the flagged rows, so a NO ANSWER alert (written later, by the grader, which has no positions) fell back to reading the layout from the page, which a grouped-row sheet cannot give: its grid is in the key's `sheet_rows`. The scanner now records every sheet's grid in `alerts.json` (`grids`: scan row to layout code and column runs, written again after a multi-version re-read with the version's own grid), and `bubble_row` rebuilds any row from it. A **Key file…** fallback for folders scanned before was considered and left out at Brandon's call: such a folder shows the whole page for those alerts. `ALERT.txt` used to be appended to by every scan into a folder, so a rescan listed the earlier scan's alerts beside its own, about readings the new results had replaced. Brandon wanted the alerts kept as a record, and the appended file made a poor one (no dates, no line between scans). Since 2026-12-09 a scan starts by moving the earlier `ALERT.txt` and `reviewed.json` into `app_data/` as `ALERT_replaced_<time>.txt` and `reviewed_replaced_<time>.json`, under the time the scan started, and passes the same time to `outputs.record`, which names the set-aside edits with it, so each scan's alerts, reviews and edits stay together. The alerts go aside when the scan starts, because the scan writes the new file as it reads; the edits still go aside only once results are recorded, so a scan that fails partway leaves the earlier results and their edits in place, with the earlier alerts already kept under the dated name.
