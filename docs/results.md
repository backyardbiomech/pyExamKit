# The Results tab

The **Results** tab is where a scan's grades are checked and corrected before they go to Canvas: the class's statistics, each question's item analysis, each student's answers, and every change you make to them. A scan opens it on its own results folder when it finishes. To open an earlier scan, click **Choose…** and pick the exam folder, its `4-results` folder, or one scan's results folder; an older scan's `ExamScanner_outputs` folder, or the folder holding it, works too. When an exam has more than one scan, a makeup beside the main stack for example, the newest opens and a menu beside **Choose…** switches between them. Each scan keeps its own edits and its own gradebook and Canvas file, so a key fixed on one is not fixed on the other: make the same edit on each. A makeup's `canvas_upload.csv` lists only the makeup's students, and importing it after the main one leaves everyone else's grade in Canvas as it was.

The tab reads the scan's results files in `app_data/`, never the gradebook. It is the source of truth: your changes are kept by the app and written into `gradebook.xlsx` and `canvas_upload.csv` when you export, overwriting both. Changes typed into the gradebook in Excel are never read back, so once you start adjusting in Excel, finish there.

**Video: Fix and export grades (Results tab)**

<a href="https://www.loom.com/share/c6a2a9327c5b4c409277339883775efd"><img src="https://cdn.loom.com/sessions/thumbnails/c6a2a9327c5b4c409277339883775efd-4d45441276ed08eb.gif" alt="Video: Fix and export grades (Results tab)" width="480"></a>

## The views

**Summary** shows the Exam stats figures ([Outputs](outputs.md#the-results) defines each one): the number of students, points possible, mean, median, standard deviation, highest and lowest score, and Cronbach's alpha, for the whole class and, with several versions, for each version. Points possible is what a student could earn rather than what the key carries, so a [lab practical](lab-practicals.md) is scored out of one form; when the students in a column are not all out of the same total it reads **varies**, and the percents beside the figures are left out. Once points have been added, each column has an **Adjusted** column beside it. The chart counts students in each letter grade, unadjusted in gray behind adjusted in blue.

Every table sorts by a column when you click its heading: numbers from high to low first, text from A to Z, and a second click reverses it. An arrow on the heading shows the order, blank cells stay at the bottom, and the order holds while you make changes.

**Questions** lists every question, each with as much of what it asked as the column shows, where it sat on each version's sheet (`A3, B17`), its key, its points, the number of students who answered it, its mean score, its discrimination, and Canvas's discrimination index. Questions with a discrimination below 0.2 are shaded. Drag a heading's edge to widen a column, and it stays where you put it. Selecting a question shows its whole text and how many students chose each answer, with the key's bars in green; a wrong answer that drew more students than the key is the thing to look for. With keys made by Build Exam, the versions are matched by bank question, so each question is listed once.

The letters here are the exam file's, not any one sheet's: a shuffled version printed its choices in another order, and the view maps them back, so one question's answers can be read across every version at once. The Students view does the opposite and shows each sheet as it was printed. Where the key recorded what the choices said, each answer is given as its letter and its text (`C — the sarcoplasmic reticulum`); a key written before the app recorded that shows letters alone, and the view says so when you select such a question. Only Build Exam writes the text, and only into keys built after it learned to, so an exam already built keeps its letters until its key is built again.

**Written** appears when the exam has written questions. It lists them, each once across the versions that printed it; selecting one shows what the question accepts for full and for partial credit, and what each student wrote as it was read, sorted so identical answers sit together, with the grade they got. [Correcting the grades](#correcting-the-grades) says how to change what it accepts.

**Students** lists every student with their version, total, and adjusted total. Selecting one shows their answer, the key, and their points on each question, and **Open marked sheet** opens their marked page. Selecting one of those questions shows what it asked and what their answer and the key said, in the letters their own version printed.

**Review** appears when the scan wrote an `ALERT.txt`. It lists each alert once with the student it is about and, for a mark on a question, the answer as it now stands; alerts not yet reviewed are shaded. Selecting one shows that part of the scanned sheet: for a mark the scanner was unsure of, the question's row with two rows on either side and the bubble in question circled; for a question with no answer scanned, the same close-up without a circle, and for anything else (light marks across a sheet, a roster match) the whole page. **Whole page** and **Close up** switch between the two. A question with no answer scanned is listed once: when it also had a light mark just under the cutoff, it appears as that mark's alert. One with no such mark had nothing in its row close to the cutoff, so it is usually a skipped question, but the close-up shows whether a very faint mark or an erasure is there. A sheet printed with its rows grouped for one exam keeps its layout in the key file, not on the page, so for those sheets the close-up needs the layout the scan saved; a folder scanned before December 2026 has none, and shows the whole page for any alert other than an uncertain mark. [Correcting the grades](#correcting-the-grades) says how to act on an alert.

**Edits** lists every change made to these results, in the order they apply, each with its note and when it was made.

## Correcting the grades

Every change is saved to `app_data/edits.json` the moment you make it, and every view is recalculated at once. Each change can carry a note (*"Q12 stem was ambiguous"*), which appears on the Edits view; the note field sits beside the buttons that make the change.

**Points added** (Summary) adds points to every student's total, for a curve or a question thrown out after the fact. Type them in the **Points added** row under **All students** and, with several versions, under any version that came out harder, then click **Apply points added** or press Return. A student gets the class's amount plus their version's. A negative number takes points away, and adjusted scores are not capped at the points possible. Set an amount back to 0 to remove it.

**Question actions** (Questions) act on the selected question. When the versions were matched by bank question, each action reaches every version that printed it, and the key is typed in the bank's letters, as the view shows it.

- **Change key** grades the question against the key you type instead of its own. Type alternatives separated by commas (`C, D`) to accept any of them, and a select-all answer as its letters together (`AC`).
- **Also accept** keeps the question's key and accepts another answer too, for a distractor that turned out to be defensible.
- **Set points** changes what the question is worth. Partial credit is scaled to the new value.
- **Full credit to everyone** gives every student who had the question its full points, and leaves the points possible as they were.
- **Drop question** takes the question out of every total and out of the points possible. It disappears from the Questions view; delete the edit to bring it back.

**Written answers** (Written) change what a written question accepts. Select the question (from Questions, **Written answers…** goes straight to it), type an answer or click a student's reading to copy it into the box, and click **Add full** or **Add partial**. Everyone whose reading is exactly that answer, capitals and spacing aside, is upgraded on every version that printed the question, using the handwriting transcriptions saved during the scan; nothing is rescanned and no API calls are made. A misspelled reading is not upgraded by a correct spelling, so add the misspelling itself or set that student's points. A new answer only raises grades. **Remove** takes an answer off the list. On one you added, that undoes the edit, and its students go back to the grades they had; on one from the scan, the answer was a key error, so everyone whose reading is exactly it gets no credit. Moving a full-credit answer to partial, by adding it with **Add partial**, gives those students half. A grade you gave by eye to a different spelling is left alone, and points set by hand still stand. Deleting the edit brings the grades back. On a [lab practical](lab-practicals.md), the source file keeps up with both. **Change key** and **Also accept** on the Questions view are off for a written question; the credit actions work as for any question.

**Scored as version** (Students) is for a student who filled in the wrong version bubble and was graded against the wrong key. Select them, pick the version their sheet really was, and click **Change**. They move into that version: scored against its key, counted in its statistics and its points possible, and listed under it in the gradebook and the Canvas file, with the version they bubbled shown beside their name. Points you had already set by hand for them follow the move. Their answers are the ones the scan read, so this fixes the key and not the reading: if the two versions group their answer rows differently on the sheet, those bubbles were read against the wrong grid and the sheet has to be scanned again. Delete the edit to put them back where the scan had them.

**An answer the scanner misread** (Review, or Students). On the Review view, select the alert and look at the letters, which start as the answer the scanner read. If they match the sheet, click **Keep as read**. If not, click letters on or off until they do; the button becomes **Set answer**. Either one moves on to the next alert not yet reviewed. Clicking the letters back to the scanner's reading on an answer you set earlier turns the button back into **Keep as read**, which removes that correction. A reviewed alert with nothing changed offers **Not reviewed**, to take the mark back. On the Students view, select the student and the question, type the answer in the **Answer** box (`B`, `AC`, or nothing for blank), and click **Set**. The answer replaces the reading and is scored like any other: a later key change scores it too, and the question's answer counts include it. Answers set this way are marked with `†`, and deleting the edit brings back what the scanner read. Which alerts you have reviewed is kept apart from the edits, so marking one changes no score and does not need an export.

**One student's points** (Students), for a regrade request: select the student, then the question in their answers, type the points, and click **Set**. Points set this way are marked with `*`, and **Clear** returns the question to its graded score. They hold even when the key changes afterward, and the tab points this out when you change a key on a question that has some.

**Undoing a change**: select it on the Edits view and click **Delete edit**. The results are recalculated as if it had never been made. **Save note** changes its note. A change made again replaces the earlier one (a second key change, new points for the same student and question, a new amount added), so the list holds what is in force. A change that no longer matches anything in the results, such as one made for a version that a later scan did not have, is shaded.

The changes apply in a fixed order whatever order they were made in: answers set by hand, then written answers, then version changes, then key changes, then credit (full credit, drop, points), then points set by hand, then points added.

## Exporting

**Export** rewrites `gradebook.xlsx` and `canvas_upload.csv` with every change in. The line under the folder says whether there are changes not yet exported. Changing a note does not count as a change.

In the gradebook, key changes, credit and points set by hand are in each points cell and so in every total; the points added fill the yellow **Points added** row on Exam stats, so the workbook still shows unadjusted beside adjusted. `canvas_upload.csv` carries the final scores, everything included, and uploads as is.

Export fails for a file that is open in Excel on Windows, which locks it. Close the file and export again; the log names the file that could not be saved.

The marked sheets (`marked/` and `marked.pdf`) are not redrawn: after a key change or a dropped question they still show the original key and points, and Export reminds you of this.

A new scan into the same folder starts over: the earlier changes were made to different sheets, so they are set aside as `app_data/edits_replaced_<time>.json` rather than applied. The earlier scan's alerts and which of them were reviewed are kept beside them, as `ALERT_replaced_<time>.txt` and `reviewed_replaced_<time>.json` under the same time, so the Review view lists only the alerts about the sheets now in the results.

## When a folder will not open

The tab needs the results files a scan writes into `app_data/`: `results.csv`, or one `results_versionA.csv`, `results_versionB.csv` and so on per version, each with its `_points.csv` and `_grading.json`. When they are missing it says what it looked for and what it found instead. A folder that still has `marked/` and `ALERT.txt` but nothing in `app_data/` except `aligned/` and `scanJPGs/` has lost its results files after the scan, since a scan writes them before it marks a single sheet; scanning the stack again recreates them.

Folders scanned before the app had a Results tab do not record how they were graded (select-all partial credit, strictness, and the default points for a bubble and a written question). They open with a note, and a key change on them rescores with the Scan tab's default settings.

---

Previous: [Outputs](outputs.md) · Next: [Lab practicals](lab-practicals.md)
