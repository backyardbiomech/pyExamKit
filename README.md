<img src="images/AppIcon.png" width="96" alt="pyExamKit icon">

# pyExamKit

A desktop app for building bubble-sheet exams from question banks, then scanning and grading them. Both halves — building and grading — share one file format and one download; there is nothing else to install.

**[Download the latest version](https://github.com/backyardbiomech/pyExamKit/releases/latest)** and follow the [installation steps](docs/installation.md).

Written by Brandon E. Jackson, Ph.D. Licensed under [GPLv3](LICENSE).

---

## What it does

The app opens to one window with five tabs, sharing a single log at the bottom. Each tab's action button sits at the bottom of the tab, above the log, and **Help**, at the right end of the row of tabs, opens the guide page for the tab you are on.

**Build Exam** turns one or more plain-text question banks into a printable exam — multiple choice, multiple answer, true/false, short answer, multiple dropdown, ordering, and matching — in up to six scrambled versions, with an answer key CSV the scanner grades against. It can also import a Canvas QTI export, so a quiz that already exists in Canvas becomes a paper exam without being retyped.

**Build Practical** turns one plain-text source file into everything a lab practical needs: an answer sheet for each pairing of questions, station placards, a setup guide, and an instructor key. The same file is the key that grades every form's sheets in one scan.

**Scan Exams** reads a stack of completed answer sheets, grades them against the key, and writes out a gradebook with an item analysis of every question, a file that imports straight into the Canvas gradebook, and a marked copy of every student's sheet. A stack of several scrambled versions produces one of each, with the versions' questions matched back to the bank.

**Results** opens a finished scan so its grades can be checked and corrected before they go to Canvas: the class's statistics, an item analysis of every question, and each student's answers. From there you can fix a key, credit or drop a question, add points, and export the gradebook and Canvas file again.

**Results** is where a scan's grades are checked and corrected before they go to Canvas. A written answer that should have counted can be accepted there, against the transcriptions already on disk, without rescanning anything.

**Standard Sheet** prints a blank answer sheet for an exam made elsewhere, and produces that same key CSV from a scanned answer sheet, either by reading the bubbles you filled in by hand or by letting you mark where the handwritten answers sit on the page.

## Where to start

**Video: Getting started**

<a href="https://www.loom.com/share/3207b09a55ca434298d9c1b652a10ac3"><img src="https://cdn.loom.com/sessions/thumbnails/3207b09a55ca434298d9c1b652a10ac3-e549161f0f76d8f4.gif" alt="Video: Getting started" width="480"></a>

Which tab you start on depends on what you already have. Every path ends on **Scan Exams**.

```mermaid
flowchart TD
    start{Is it a lab<br/>practical?} -- Yes --> P[Build Practical tab]
    start -- No --> src{Where are<br/>the questions?}
    src -- In a question bank<br/>text file --> B[Build Exam tab]
    src -- In a Canvas quiz --> Q[Build Exam tab:<br/>Import QTI…] --> B
    src -- Somewhere else;<br/>I only need to grade --> S[Standard Sheet tab:<br/>Make Answer Sheet…]
    S --> key{Grade this exam<br/>more than once?}
    key -- Yes --> K[Standard Sheet tab:<br/>Build Key from Exam Scan…]
    key -- No --> F[Fill in a sheet as the key;<br/>scan it first in the stack]
    P --> scan[Scan Exams tab]
    B --> scan
    K --> scan
    F --> scan
    scan --> R[Results tab:<br/>check, correct, export]
```

**A lab practical.** Write the practical as one source file ([Lab practicals](docs/lab-practicals.md)) and build it on the **Build Practical** tab, which writes the form sheets, placards, setup guide, and instructor key. On **Scan Exams**, choose the copy of the source file the build put in `2-keys/` as the key. A practical graded before, with a key CSV for each form, can be converted to a source file with the tool that guide describes.

**An exam in a question bank.** Write or collect the questions in the [question bank format](docs/question-bank-format.md) and build on the **Build Exam** tab, which writes the exam, its answer sheet, and a key CSV for each version ([Building an exam](docs/building-exams.md)). On **Scan Exams**, choose that key.

**An exam in Canvas.** Export the quiz from Canvas as QTI, and on the **Build Exam** tab click **Import QTI…** to turn it into a question bank ([Importing a Canvas quiz](docs/importing-canvas-quizzes.md)). From there it is the path above.

**An exam made somewhere else**, when you only need the grading. Print a blank sheet from **Make Answer Sheet…** on the **Standard Sheet** tab ([Answer sheets](docs/answer-sheets.md)). If you will grade the exam again, fill in a sheet as the key, scan it, and turn it into a key file with **Build Key from Exam Scan…** on the same tab ([Building a key](docs/building-keys.md)). For a one-time grading, skip the key file: put your filled-in key sheet first in the stack and scan without one.

**Where the files go.** **New exam…** and **New practical…** make one folder per exam, sorted by stage: `0-source/` for the questions you wrote for it, `1-print/`, `2-keys/`, `3-scans/` for the scanned stack, and `4-results/` for the grades. On **Scan Exams**, **Choose exam folder…** loads the keys, the scan, and the class roster kept beside the exam folders in one step. A folder from an earlier version of the app can be sorted the same way with **Tidy exam folder…** ([The exam folder](docs/building-exams.md#the-exam-folder)).

**After grading**, the scan opens on the **Results** tab. If the key turns out to have been too strict on written answers, its **Written** view loosens it and upgrades the students it should have credited, without rescanning ([Open-ended questions](docs/open-ended-questions.md#changing-the-key-afterward)).

## Documentation

1. [Installation](docs/installation.md) — download a packaged app, or run from source
2. [Question bank format](docs/question-bank-format.md) — how to write the plain-text file the exam is built from
3. [Building an exam](docs/building-exams.md) — the Build Exam tab: pools, versions, shuffling, and what it writes out
4. [Importing a Canvas quiz](docs/importing-canvas-quizzes.md) — turning a QTI export into a question bank
5. [Answer sheets](docs/answer-sheets.md) — the printable sheets, and how far you can modify them
6. [Building a key](docs/building-keys.md) — the Standard Sheet tab, plus the key CSV format
7. [Scanning and grading](docs/scanning-and-grading.md) — the Scan Exams tab and how each score is calculated
8. [Class rosters](docs/roster.md) — putting names on results by ID, from a Canvas export or your own spreadsheet
9. [Open-ended questions](docs/open-ended-questions.md) — handwriting transcription, on-screen grading, and changing the key afterward
10. [Outputs](docs/outputs.md) — every file the app writes and what to do with it
11. [The Results tab](docs/results.md) — statistics, item analysis, fixing a key, crediting or dropping a question, adding points, and exporting to Canvas
12. [Lab practicals](docs/lab-practicals.md) — writing a practical's source file, building its sheets and placards, and grading every form in one stack
13. [FAQ and troubleshooting](docs/faq.md)
14. [History](docs/history.md) — why a biology professor wrote a Scantron replacement, and how it became pyExamKit

Design notes and implementation history live in [docs/dev/](docs/dev/). They document why parts of the app are built the way they are, and are aimed at anyone modifying the code rather than at anyone using it.

## Related

The question bank format is shared with [qtiConverter](https://github.com/backyardbiomech/qtiConverter), which converts the same plain-text file into a Canvas QTI package. One bank file can feed both a paper exam and a Canvas quiz.
