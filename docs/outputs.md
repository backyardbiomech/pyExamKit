# Outputs

Everything a scan produces lands in a results folder of its own, named after the scan. For a scan in an exam folder's `3-scans/` ([Building an exam](building-exams.md#the-exam-folder)), that is `4-results/<scan name>/`: `3-scans/Exam_1_scans.pdf` is graded into `4-results/Exam_1_scans/`, and a makeup beside it, `3-scans/makeup.pdf`, into `4-results/makeup/`. A scan anywhere else is graded into `ExamScanner_outputs/<scan name>/` beside it, so two scans in one folder no longer replace each other's results. In each, files you are meant to use sit at the top level; files the app uses to do its work sit in `app_data/` and can be deleted once you have what you need.

An `ExamScanner_outputs/` from before this change, with its files directly inside it, keeps being used that way by a scan in the same folder, so its results are never split between two shapes. **Tidy exam folder…** on Build Exam moves it into a folder named after its scan.

| File | What it is for |
|---|---|
| `gradebook.xlsx` | Every answer and every point, with live totals and an item analysis of each question |
| `canvas_upload.csv` | Import into the Canvas gradebook as is |
| `ALERT.txt` | Sheets and marks to check before entering grades; only there when something needs checking |
| `marked/`, `marked.pdf` | Each student's sheet marked right and wrong |
| `exam_key.csv` | Only when the key was scanned rather than loaded: the key, to load next time instead of scanning it again |

Scanning the same file again replaces these files, but leaves anything an older version of the app wrote there (`results.csv`, `resultsforCanvas.csv`, `results_gradebook.xlsx` and the like). Delete those so they are not mistaken for the new results.

## The results

Both files are written by the app: by the scan and by **Export** on the [Results](results.md) tab, which is where keys are fixed, questions credited or dropped, points added, and single scores corrected before the files go to Canvas. Each time, both are overwritten with the scan's results and every change made on the Results tab. The app never reads them back, so a change typed into the gradebook is lost at the next export; once you adjust in Excel, finish there.

**`gradebook.xlsx`** is the working copy of the grades. Each question gets an answer column and a points column, the key is on a highlighted row at the top with each question's points beside it, and **each student's total is a live `SUM` formula**, so changing a points cell after a regrade discussion updates the total immediately. The key row shows the acceptable answers for written questions, pipe-separated. Students are listed in the order they were scanned. Where the students are not all out of the same total, a **Possible** column after **Adjusted** gives each one the points on their own sheet, and the figures on Exam stats use it. With a key made by Build Exam, a **Question** row under the headers gives each question's text, with the part a row grades (a dropdown, an ordering position, a matching item) in brackets after it.

Three rows under the students summarize each question's points column: the **Mean** and **Median** points earned, and Canvas's **Discrimination index**. The index splits the class by total score and subtracts the mean fraction of the question's points earned by the bottom 27% from that earned by the top 27%, so it runs from −1 to +1: +1 when every top student earned the points and no bottom student did, 0 when both groups did equally well, and negative when the bottom group did better. Canvas treats 0.25 and above as good. Students tied with the one at a cutoff all join that group, so with a small class and many tied totals the groups can hold more than 27% of it. All three rows are formulas, like the totals, so they follow any points you correct. A student whose form did not include a question (a lab practical) has a blank rather than a zero there and is left out of that question's numbers. The **By question** tab (below) has the same rows, across versions.

The first tab, **Exam stats**, opens with the **adjustment**: a yellow **Points added** row, filled with the points added on the Results tab, where you can also type points to add to every student's score, for a curve or a question thrown out after the fact. The **All students** cell applies to the whole class; with several versions there is also a cell per version, and a student gets the class amount plus their version's, so a version that came out harder can get extra. A negative number takes points away. Each gradebook tab has an **Adjusted** column beside **Total** that adds them, and everything below on Exam stats shows the adjusted figures beside the unadjusted ones. Adjusted scores are not capped at the points possible. Points added on the Results tab are in `canvas_upload.csv` too; points typed here in Excel are not, and the **Canvas scores** tab (below) is how to get them into Canvas.

Below the adjustment, Exam stats summarizes the totals: the number of students, the points possible, the mean, median, standard deviation, highest and lowest score, with the mean, median, highest and lowest also as a percent of the points possible. Each column of figures is followed by an **Adjusted** column computed the same way from the adjusted totals. With several versions there is a pair for the whole class and a pair per version; when the students in a column are not all out of the same total, its points possible reads **varies** and the percents are left out, since no one total applies. The points possible are what a student could earn, not what the key carries: on a [lab practical](lab-practicals.md), where each form holds half the questions, that is the form's total.

**Reliability** is Cronbach's alpha: how consistently the questions rank students, from each question's variance against the variance of the totals. On questions scored all or nothing it is the same number as KR-20. It runs up to 1, rises with the number of questions, and can fall below 0 when questions disagree. The class figure needs every version's questions matched, so it comes from the By question tab and is blank for versions whose keys cannot be matched. A lab practical leaves blanks for questions not on a student's form, and alpha is only approximate when data are missing that way.

Below that, the **grade distribution** counts students in each letter grade by percent of the points possible, each student against the total on their own sheet: A 93–100%, A− 90–92%, then B, C, and D each split into − (80–82%), plain (83–86%), and + (87–89%) the same way, and F split into close (50–59%) and low (below 50%). Each band includes its lower bound and stops short of the next, so 82.9% is a B−. A second pair of columns counts the adjusted scores, where a score above the points possible counts as an A, and the bar chart shows both, unadjusted in gray and adjusted in blue. Every number on the tab is a formula over the gradebook tabs, so it follows any points you correct and any adjustment you type.

The **Item analysis** tab has one row per question: its text (with a key made by Build Exam), its key, its points, how many students answered it, the mean score (the fraction of its points students earned on average, so 0.9 is an easy question), its discrimination, and how many students marked each choice. The key's letters are bold among the choice counts, so a distractor that drew more students than the key stands out.

Discrimination here is not the index on the gradebook tabs: it is the correlation between a student's score on the question and their score on the rest of the exam. A good question is answered correctly more often by students who did well overall, and has a positive discrimination. A question near zero does not separate strong students from weak ones, and a negative one was answered correctly more often by weaker students; that usually means a wrong key, an ambiguous stem, or a distractor that is defensibly right. Questions below 0.2, a common rule of thumb, are shaded and marked in the **Look at** column. With a small class these numbers move a lot from one student to the next, so read them as a pointer to questions worth rereading, not a verdict.

The last tab, **Canvas scores**, is for finishing in Excel: it is `canvas_upload.csv` with the adjustment on Exam stats added, as it stands in the workbook: the same header, the same Points Possible row, and the same students in the same order, so its column F lines up with the file's scores row for row. When the points were added on the Results tab, the file already carries them and there is nothing to paste. To upload an adjustment typed in Excel, copy F3 down to the last student, open `canvas_upload.csv`, and paste over its F3. The unadjusted score sits in column H for checking. Paste values (in Excel, **Paste Special → Values**) so the CSV gets numbers rather than formulas.

**`canvas_upload.csv`** imports straight into the Canvas gradebook (**Grades → Import**), with every change made on the Results tab in its scores, points added included. It has Canvas's own header: `Student` (Last, First), `ID`, `SIS User ID`, `SIS Login ID`, `Section`, and one column named for the exam, then a `Points Possible` row, then one row per student sorted by name. Canvas matches students by SIS User ID and asks which assignment the column belongs to, so the column name need not match the assignment. `ID`, `SIS Login ID` and `Section` are left blank; Canvas rejects the file as an invalid header row without them. The name comes from the exam's title in a key made by Build Exam, and otherwise from the folder holding the scans. The SIS User ID is the bubbled ID with a prefix in front, `L` by default, which is how Canvas stores Longwood IDs; change it in **Sheet settings…** or under **More options** on the Scan tab, which edit the same setting. The file is in the same format as a Canvas gradebook export, so it also works as a [class roster](roster.md).

**`ALERT.txt`** appears only when something needs attention, and it is the file to check before entering grades. It names every student and question where no answer could be read at all (usually a badly scanned sheet rather than a skipped question). It lists marks the scanner was unsure of (`CHECK MARK`) and sheets marked very lightly (`LIGHT MARKS`). With a class roster loaded, it lists IDs not on the roster, IDs corrected by one digit, and two sheets reading as the same ID (`ROSTER`). Each line gives the scan number, which is the sheet's position in the stack. The [Results](results.md) tab's Review view lists these alerts beside the part of each sheet they are about. A new scan into the folder starts a new `ALERT.txt`, and keeps the earlier one as `app_data/ALERT_replaced_<time>.txt`, with the record of which alerts were reviewed as `reviewed_replaced_<time>.json` and the edits as `edits_replaced_<time>.json`, all three under the time that scan started.

## The marked sheets

**`marked/`** holds one JPG per student, named from the last name, first name, and student ID, and marked with that student's results. These are made to hand back electronically if you want. In Canvas, open the exam assignment in SpeedGrader, find the comment box for each student, and attach their file — on a Mac you can drag the file from the Finder directly onto the attach button.

Two students with the same name and no ID would produce the same filename, and the second would overwrite the first.

**`marked.pdf`** is every marked sheet including the key, in one file, for your own records.

The marks mean:

- a green **C** on a correct answer
- a red **X** on an incorrect answer
- a blue **#** on a correct answer the student did not mark, when **show the correct answers on marked sheets** is on
- on a written answer, the **points** it earned: green for full credit, orange for partial, a red **0** for none (on the key's own sheet, the points the question is worth)

A student who marked B when the answer was A gets a red X on B and a blue # on A. On a genuine select-all question a student can collect green C's, red X's, and blue #'s all on one question.

## Multiple versions

A stack graded against several versions' keys still produces one of each file. `gradebook.xlsx` has a tab per version, each numbered and lettered as that version's sheet was, so a student's question about their Q17 is answered on their own version's tab. The marked sheets for every version go into the one `marked/` folder and `marked.pdf`, and `canvas_upload.csv` lists every student.

With keys made by Build Exam, the versions are also combined question by question. Each key records which bank question sits at each position and where each choice sat in the bank, so the **By question** tab lists every student in one table with a column per bank question, answers translated back to the bank's letters, and **Item analysis** reports each bank question once, across all versions. A question is named by its bank file and block number, `bank.md#12` for the twelfth question block in `bank.md`; a question that takes several rows (dropdowns, ordering, matching) adds the row, `bank.md#12.3`. **On sheet** gives where it was printed on each version, `A3, B17`. Keys made before this, or made any other way, grade as before, and their item analysis is per version.

A lab practical's outputs differ a little: a `form` column, blanks for questions not on a student's form, and marked pages per student. [Lab practicals](lab-practicals.md#what-the-results-hold) has the details.

## app_data/

**`results.csv`** (or `results_versionA.csv` and so on, one per version) holds the answers as read and graded, one row per student with the key first; `results_points.csv` beside it holds the points each student earned on each question, and `results_grading.json` what each question is worth. These are what `gradebook.xlsx` and `canvas_upload.csv` are built from, and what the Results tab starts from. `outputs.json` lists which results files the last scan produced. These files are never changed after grading.

**`edits.json`** holds every change made on the [Results](results.md) tab, each with its note, and records which of them the gradebook and Canvas file were last exported with. Deleting it undoes every change at the next export. A new scan into the folder renames it `edits_replaced_<time>.json`, since its changes were made to different sheets.

**`aligned/`** holds every page after skew and scale correction. These are what the **Re-read without aligning again** option reuses, so keeping them makes a second pass at a different fill cutoff nearly instant. They are also unmarked copies of every sheet, which is worth keeping if you want to delete the original scans.

**`scanJPGs/`** holds the page images extracted from a scanned PDF. The app converts a PDF to images and works on those.

**`results_openq_transcriptions.json`** holds every handwriting transcription, and **`results_openq_answers.json`** holds the acceptable-answer lists as they stood at the end of grading. Together they are what lets the [Written](results.md#the-views) view of the Results tab accept an answer without rescanning. **`results_openq_gradeconfig.json`** records the grading settings that run used, and a `results_openq_progress.json` appears mid-run so an interrupted session can be resumed; it is removed when grading finishes.

Delete `app_data/` and the gradebook and Canvas file stay valid, but the Results tab can no longer open the folder, and accepting written answers later and fast re-reads at a new fill cutoff are no longer possible.

---

Previous: [Open-ended questions](open-ended-questions.md) · Next: [The Results tab](results.md)
