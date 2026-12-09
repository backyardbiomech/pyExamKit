# Building an exam

The **Build Exam** tab turns one or more [question bank files](question-bank-format.md) into a printable exam and the answer key CSV that [Scan Exams](scanning-and-grading.md) grades against. It writes an HTML version to print, a PDF of it to send, and a Markdown version to keep or post.

**Video: Build a bubble exam**

<a href="https://www.loom.com/share/200069b1b3fe417dacc58b88294a0f79"><img src="https://cdn.loom.com/sessions/thumbnails/200069b1b3fe417dacc58b88294a0f79-516b9a063ca769ee.gif" alt="Video: Build a bubble exam" width="480"></a>

## Where the questions come from

**Exact File** uses one bank file exactly as written, every question, in file order. Use it when the bank *is* the exam.

**Question Pools** draws a random sample from each of one or more bank files. Add a file with **Add Pool File…** and it appears in the table with the number of questions it actually contains under **In Bank**. The **# to pull** column defaults to ten, or to the bank's own total if the bank holds fewer than ten. 


**Import QTI…**, beside those two choices, builds a pool from a Canvas quiz export instead of a file you wrote, and switches the tab to **Question Pools**. See [Importing a Canvas quiz](importing-canvas-quizzes.md).

Points resolve in three layers, most specific first. A `(N pts)` line inside the bank file always wins. Failing that, the pool's own **Pts/Q** column applies to every question drawn from that pool. Failing that, the exam-wide **Default pts/question** applies. The running total under the pool table shows both the question count and the point total as you go.

## Versions and shuffling

**Shuffle question order** and **Shuffle answer order** are independent. Shuffling answers rearranges the choices within each question, and within each dropdown of a multiple dropdown question.

Two kinds of question are scrambled whether or not you ask for it, because their source order is the answer. Ordering questions are always printed out of order, and matching questions always have their right-hand options scrambled. See [Question bank format](question-bank-format.md) for why.

One case is *un*-shuffled on purpose. When every choice in a question is a single capital letter — `A`, `B`, `C`, `D` — it's assumed the choices are pointing at labels on a diagram rather than standing on their own, so they are sorted alphabetically no matter what the shuffle settings say. Bubble A then always means label A on the figure.

**Number of versions** generates up to six lettered versions, A through F, in one pass. Six is the ceiling because the six-bubble answer sheet cannot encode a seventh.

**Use same questions across all versions** changes what "version" means. Left off, each version draws its own fresh random sample from the pools, so version B may ask about things version A never mentions. Turned on, all versions ask the identical set of questions and differ only in order. Same-questions versions are the ones to use when the versions have to be comparable to each other. They also share one answer sheet when the exam has short-answer, ordering, matching, or dropdown questions: version A is shuffled freely, and every other version keeps each of those questions at version A's position and shuffles only the questions between them, so the writing boxes and the gaps around grouped questions are on the same rows for everyone. The items within an ordering or matching question are still shuffled per version.

**Add version identifier question** appends — or, set to first, prepends — a synthetic question that instructs each student to fill in the bubble for their version letter. That one bubble is what lets the scanner sort a mixed stack of sheets and grade each one against the right key. The current answer sheets have version bubbles in their header, and the exam prints its version letter once, at the end, with a line telling the student to bubble it; so this option is only needed when students will use the older sheets. It occupies a question slot like any other question, but is worth zero points. The default is to make it the last question so students can't easily find the version when passing out exams.

## Font size and page breaks

**Font size** sets the size of the text on the exam, in five steps: smaller (9 pt), small (10 pt), medium (11 pt), large (13 pt), and larger (16 pt). Medium is the default. A larger size gives the exam more pages rather than cramming each one, which makes it the setting to reach for when a student's accommodation calls for large print.

The exam asks the browser never to split a question across two pages when it prints, so a question's stem, image, answer choices, and ordering or matching slots stay on one page, and a question that does not fit in the space left starts the next page instead. That leaves blank space at the bottom of some pages, especially on an exam with many images. Chrome and Edge honor the request; in another browser, check the print preview. A question taller than a whole page still splits, since there is nowhere else for it to go.

## The exam folder

Each exam gets a folder of its own, named after its title, and everything about that exam stays in it, sorted by the stage it belongs to:

```
Title/
├── Title.exam.json     the exam's settings and the exam as printed
├── 0-source/           the questions you wrote for this exam, and their images
├── 1-print/            the exams, PDFs, and answer sheet to print
├── 2-keys/             the keys to load on the Scan tab
├── 3-scans/            empty until the exam is given: put the scanned stack here
└── 4-results/          one folder of grades for each scan in 3-scans/
```

`0-source/` is for a source written for this exam only. Keep it and its images there, and the exam folder holds everything about the exam: it can be copied to next semester's course folder, or moved, and still build, because the config names the source relative to itself. A question bank you draw from for several exams is different: keep it in one bank folder for the course (such as `BIOL206/question_banks/`), outside any exam, and the config points at it there. A source in `0-source/` builds into the exam folder holding it, whatever the output folder says.

The class roster belongs to neither: it is the same for every exam in a course that term, so keep one in the folder that holds the exam folders (such as `BIOL206_F26/exams/roster.csv`, beside `FinalExam/`) rather than a copy in each exam folder. **Choose exam folder…** finds it there; a roster in an exam folder itself wins, for the odd exam given to a different group. Tidy never moves a roster.

The Scan tab's and Results tab's file dialogs open in the right one of these, for whichever exam you last worked on. **Choose exam folder…** on the Scan tab loads the keys from `2-keys/`, the class roster (below), and, when one scan is waiting in `3-scans/`, the scan too. A makeup goes in `3-scans/` beside the main scan, as its own PDF or JPG, and its grades get their own folder in `4-results/` ([Outputs](outputs.md)).

### Starting a new exam

**New exam…** asks for a title and where to put the exam, and makes the folder: the stage folders, the config, and `0-source/Title_questions.md`, a question bank holding one example of each common question type. The bank opens in your editor and the tab is filled in to build from it, so the next steps are to replace the examples with your questions and click **Generate Exam**. A bank you share across exams can stay where it is instead: point the tab at it as usual, and the build still makes the exam folder.

### Tidying an old exam folder

Exams built before the stage folders keep working as they are, and building one again writes into it the old way, so no exam is ever half in each layout. **Tidy exam folder…** moves one into the new layout: choose the exam's folder (the one holding `Title.exam.json`), and it lists every move it would make before making any. It also finds the scan PDF and the `ExamScanner_outputs` folder that sit beside an old exam folder, but only when the grades record that exam's title, so another exam's grades in the same place are left alone; anything it cannot place is listed for you to move by hand. Nothing is deleted or overwritten, your roster is never moved, and every move is written to `tidy_log.txt`. An exam built from one source written for it (the **exact file** mode) also gets that source and the images it names moved into `0-source/`, and the config pointed at the new place. When the source sat in the folder holding the exam folder, as `FinalExam/BIOL206_Final.txt` beside `FinalExam/Final_Exam/`, and nothing else in that folder is an exam, the exam folder's contents move up a level, so `FinalExam/` itself becomes the exam folder; anything else there (a folder of scans, say) is listed and left at its top. You can choose either folder to tidy. A source another exam also builds from is left where it is, as a shared bank. It does the same for an old lab practical folder ([Lab practicals](lab-practicals.md)), and for an `ExamScanner_outputs` folder on its own. The same command runs from the pyExamKit folder:

```bash
uv run python exam_folder.py tidy path/to/Title
```

which only lists the moves until you add `--yes`.

## Output folder and what lands in it

Choose an **Output folder**, then click **Generate Exam**. Each build goes in its own exam folder inside the one you chose, named after the exam title (an exam titled `Title` lands in `Title/`), so the output folder can safely be the folder your banks live in. If an exam was already built under the same title, the app asks before replacing it. **Yes** deletes the old exam files, keys, and config and builds a new exam in their place; **No** leaves the old exam alone. A new build draws new questions and new keys, so if the old exam has been handed out, answer No and give the new one a different title. Reprinting a saved exam (below) doesn't ask, because it prints the same exam again. For each version the app writes, to `1-print/` (and the key to `2-keys/`):

- `Title_vA.html` — the exam laid out for printing, with MathJax for any equations (at a size other than medium, the size is added to the name, as in `Title_vA_large.html`)
- `Title_vA.pdf` — the same exam printed to PDF, ready to send to the accommodations office or anyone else who needs a file (named like the HTML, so `Title_vA_large.pdf` beside `Title_vA_large.html`)
- `Title_vA.md` — the same exam as Markdown - you probably won't use this
- `Title_vA_key.csv` — the answer key, in the format [Scan Exams](scanning-and-grading.md) reads

It also writes `Title_answer_sheet.pdf`, the [answer sheet](answer-sheets.md) for this exam: sized to its number of answer rows, headed with the course and title, with a numbered writing box for each short-answer question, and with the rows of each ordering, matching, and dropdown question set off together by gaps. The key records where each box is and where the rows are, so the scanner crops the handwriting without being told; a sheet with grouped rows must be scanned with its key file (see [Answer sheets](answer-sheets.md#rows-grouped-by-question)). When versions draw different questions, their short-answer and grouped questions can land on different rows, and each version then gets its own `Title_vA_answer_sheet.pdf`, marked "Form A" in small print at the bottom. Each must be handed out with its own exam, so turn on **Use same questions across all versions** when you can. The log says which, and warns if the written questions do not fit (the boxes need an exam of 90 or fewer answer rows).

Once per build it also writes `Title.exam.json`, the settings and the exact exam, for reprinting later (see below).

Any images the questions use are copied into an `images/` folder beside the exam in `1-print/`, so that folder can be moved or shared on its own without breaking the exam. Don't move the html file to a different folder though unless you also bring the images folder. When two banks each have a different image with the same name, the second is copied as `cell_2.jpg` (and so on) and the exam points at the renamed copy; nothing already in `images/` is overwritten.

Equations are drawn by MathJax, which loads from the internet when the exam is opened, so open the exam on a connected computer before printing it.

Every printed page has a footer with its page number, so a dropped stack can be put back in order. The version letter appears nowhere on the first page or in the footer, so students cannot compare versions with a neighbor; when more than one version is built, it is printed once, at the end of the exam. Chrome and Edge print this footer; Safari and Firefox leave it off. Leave the print dialog's own **Headers and footers** option unchecked, since it adds the file path and date.

The PDF is printed by Chrome or Edge, run in the background, so it matches what the browser's own print dialog gives, footer and equations included; it takes a few seconds per build. If neither browser is installed, the log says so and only the HTML is written.

**Print at 100%.** The exam PDF and the answer sheet PDF are laid out with safe printing margins (each page is shrunk to 90% and centered), so printing them at 100% (actual size) is safe for most printers, and the page footer is not cut off. "Scale to fit" is harmless but not needed. The HTML printed from a browser is not shrunk, so a printer with wide margins may need "scale to fit" there. The students bubble their answers on the separate [answer sheet](answer-sheets.md) written with the build, not on the exam pages, so the exam itself can be printed double-sided and collected without being marked up.

## Saving and reprinting an exam

Every build writes `Title.exam.json` to the build's folder. It holds every setting on the tab (title, course, source files, counts, points, shuffle and version options, font size, and the output folder) and the exam exactly as it was printed: each version's questions in order, with their answer choices in order. **Load Config…** reads one back. **Save Config…** writes the settings on demand, and the saved exam with them while the reprint box described below is checked.

When a loaded config holds a printed exam, a checkbox appears under the config buttons, already checked: **Reprint the saved exam (same questions, order, and answer keys)**. Generate then prints those versions again without drawing a new sample, so the answer keys still match copies already handed out. This is how to make a large-print copy for one student: load the config, set **Font size** to large or larger, and click Generate; the new file is named with its size, so it sits beside the original instead of replacing it. A reprint takes question text from the config, not from the bank files, so editing a bank afterward does not change it. Images are still read from the bank's folder, so leave those where they are.

Uncheck the box to build from the source files instead. That draws a fresh random sample and a fresh scramble, so a make-up exam that has to be different but equivalent is a matter of loading last week's config, unchecking the box, giving it a new title (say, `Exam 1 makeup`), and clicking Generate. The box also appears right after a build, unchecked, so the exam just made can be reprinted at another size without reloading anything.

## Watch the log

The log at the bottom of the window is where the builder reports everything it could not do: bank blocks it could not parse, Canvas-only question types it skipped, matching questions whose correct answers exceed the sheet's six options, ordering questions that are too long or numbered wrong, pools that came up short, and images that could not be found. None of these stop the build — you get an exam either way — so the question count on the printed page is the number to reconcile against what you expected.

One warning deserves particular attention. If the exam needs more than **150 answer-sheet slots**, the log gives a warning, and every question past 150 prints normally but has nowhere to be bubbled. Ordering, matching, and multiple dropdown questions each take one slot per item, so an exam of 90 questions can easily need 130 slots.

---

Previous: [Question bank format](question-bank-format.md) · Next: [Importing a Canvas quiz](importing-canvas-quizzes.md)
