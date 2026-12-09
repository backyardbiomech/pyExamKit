# Design notes

These document why parts of pyExamKit are built the way they are. They are aimed at anyone modifying the code, not at anyone using the app — for that, start at the [documentation index](../../README.md#documentation).

Each is dated and reflects what was true when it was written. Where one describes a decision that has since been made and implemented, it stays as the record of the reasoning rather than being rewritten into the present tense.

- [answer-sheet-redesign.md](answer-sheet-redesign.md) — the generated answer sheet, the adaptive bubble reader that replaced the single darkness threshold, and roster matching by ID.
- [folder-layout-proposal.md](folder-layout-proposal.md): why each exam folder is laid out by stage (print, keys, scans, results), how results are kept one folder per scan, how old folders keep loading and are tidied, and what changed from the design when it was built.
- [grouped-answer-rows.md](grouped-answer-rows.md) — why a built sheet moves its gaps to keep each ordering, matching, and dropdown question's rows together, how the key carries the row positions, and why those questions are pinned across versions.
- [lab-practicals.md](lab-practicals.md) — lab practicals built from one markdown source that is also the key: stations with questions A to D, form sheets that print their form as squares, and grading every form in one stack.
- [ordering-matching-spec.md](ordering-matching-spec.md) — how ordering and matching questions map onto a six-bubble answer sheet: the slot model they share with multiple dropdown questions, the trimming rules, and how points are divided across a question group.
- [outputs-cleanup.md](outputs-cleanup.md) — why a scan writes one gradebook and one Canvas file however many versions it held, how keys record each question's place in the bank so shuffled versions can be analyzed question by question, and what the item analysis computes.
- [pdf-output-plan.md](pdf-output-plan.md) — the direct-PDF exam renderer that shipped in v3.2.4: how it kept each question whole on a page, the MuPDF behaviors it had to work around, and why it was withdrawn for HTML so equations could be typeset.
- [qti-import.md](qti-import.md) — what a Canvas QTI export actually contains, why the reader keys on XML structure rather than on Canvas's identifiers, where the bank format forced a translation, and what the test fixtures are.
- [results-tab.md](results-tab.md) — the planned Results tab: a scan's folder as the archive, an edit list layered over it for key fixes, credit, overrides and adjustments, statistics computed in one module for the tab and the workbook, and the export to Excel and Canvas.
- [alert-review.md](alert-review.md) — the Results tab's Review view: ALERT.txt as a list beside a crop of each flagged row, and an answer edit that replaces what the scanner read so the points follow.
- [written-answers-in-results.md](written-answers-in-results.md): why the Re-grade tab became a kind of edit on the Results tab, and what that changed.
- [scanner-packaging-options.md](scanner-packaging-options.md) — the audit that established the scanner's entire scipy and scikit-image surface is eight function calls, the three ways out of that, and the measured result of taking the OpenCV route.
