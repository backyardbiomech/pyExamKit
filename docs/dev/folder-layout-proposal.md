# Exam folder layout: proposal

Written 2026-12-09, not implemented. Brandon decides; the open questions are at the end.

An exam's files end up spread over one folder in a way that does not say what each file is for. The bank files sit at the top, the build adds a folder named after the exam holding exams, keys, answer sheets and the config all together, the scan PDF and the roster get dropped in wherever there is room, and the scan adds `ExamScanner_outputs/` beside the PDF. When it is time to scan, nothing on disk says which of those files the Scan tab wants, and every Scan tab file dialog opens wherever the last dialog left off. This proposal gives the folder a fixed shape by stage, has the app put each file in its stage, and has each dialog open in the stage it reads from.

## What the app reads and writes today

Every path below was traced in the code; nothing else in the app creates folders or picks default locations.

```
<output folder chosen on Build Exam>/        often the folder the banks live in
├── skin.md, skeleton.md, …                  banks: the user's; read by Build Exam (absolute paths saved in the config)
├── Exam_1/                                  build_folder(): one per exam title       build_tab.py:83
│   ├── Exam_1.exam.json                     config + exam as printed                 build_tab.py:88, exam_config.save_config
│   ├── Exam_1_vA.html, Exam_1_vB.html       renderer.to_html                         renderer.py:51
│   ├── Exam_1_vA.pdf, …                     browser_pdf.print_all, beside the HTML
│   ├── Exam_1_vA_large.html/.pdf            a reprint at another font size, beside the original
│   ├── Exam_1_vA.md, …                      renderer.to_markdown (importable markdown)
│   ├── Exam_1_vA_key.csv, …                 exam_key_writer.save_key; what the Scan tab loads
│   ├── Exam_1_answer_sheet.pdf              write_answer_sheets (or _vA_answer_sheet.pdf per version)
│   └── images/                              renderer copies question images here
├── Exam_1_scans.pdf                         the user's scan; anywhere they like
├── class_roster.csv                         the user's roster; anywhere they like
└── ExamScanner_outputs/                     scanner.py:157, beside whatever scan was chosen
    ├── gradebook.xlsx, canvas_upload.csv    outputs.write (scan and Results-tab Export)
    ├── ALERT.txt                            scanner.py:236, :595
    ├── exam_key.csv                         scanner.py:800, only when the key was scanned
    ├── marked/, marked.pdf                  scanner.py:165, :700 and three more output() calls
    └── app_data/                            outputs.APP_DATA
        ├── results.csv | results_versionA.csv …, *_points.csv, *_grading.json
        ├── outputs.json                     manifest (file names, no paths)
        ├── edits.json, edits_replaced_*.json   edits.py
        ├── results_openq_*.json             openQ.py:1372-1401
        ├── aligned/                         scanner.py:163
        └── scanJPGs/                        init_functions.splitpdf, scanner.py:181
```

A lab practical follows a different path. Build Practical defaults its output folder to `<Title>_practical/` beside the source `.md` (`practical_build.default_outdir`, used by both the tab and the `practical_build.py` command line) and writes form sheets, placards, the setup guide and the instructor key there. The source `.md` itself is the key the Scan tab loads, and its `image:` paths are relative to it, so it cannot move away from its images. Scans and results then follow the same rule as a written exam.

The rules that produce this shape are few. Build Exam writes everything into `<output folder>/<title>/` (`build_folder`). The scanner writes into `ExamScanner_outputs/` inside whatever folder holds the scan file (`scanner.py:155-157`), and in JPG mode it reads every `.jpg` in that folder (`init_functions.filenames`), which is why the scanning guide asks for a folder holding nothing else. The Results tab opens `ExamScanner_outputs/` or the folder holding it (`results_model.open_folder:53`). The key loader takes one key and finds its sibling versions in the same folder (`scan_keys._siblings`). Nothing else is inferred from location.

The file dialogs mostly do not help. On Build Exam every dialog opens in the output folder or the last bank's folder (`build_tab._output_dir`, `_existing_dir`), which works. On the Scan tab, the key (`gui._browse_key_file:607`), scans (`gui.button_browse_callback:730`) and roster (`gui._browse_roster:615`) dialogs pass no `initialdir`, so they open wherever Tk last was. The Results tab's **Choose…** (`results_tab._choose:433`) passes none either. The key editor's and key builder's save dialogs (`openQ.py:2091`, `:2957`) and their template-image pickers (`openQ.py:1894`, `:2351`) pass none. The only setting that persists across launches is `~/.pyexamkit_config.json` (`ai_ocr.CONFIG_PATH`), which holds the API key and school settings; no folder is remembered.

Two facts constrain any move. The results folder is relocatable: `outputs.json` stores file names rather than paths, and no JSON in `app_data/` stores an absolute path, so `ExamScanner_outputs/` can be renamed or moved and still open. The config is not: `Exam_1.exam.json` stores absolute paths to the banks (needed, since banks live outside the exam) and to the *parent* output folder, which `load_config` puts back in the Output folder field; a reprint of a moved exam therefore writes to where the exam used to be.

## Proposed layout

The build folder becomes the exam folder, and everything about that exam lives inside it in numbered stage folders, so Finder lists them in the order they are used:

```
Exam_1/                         the exam folder (what Build Exam makes today, renamed in the docs only)
├── Exam_1.exam.json            unchanged name and place: the exam's identity, and what Load Config opens
├── 1-print/                    what goes to the copier, and what it is made from
│   ├── Exam_1_vA.pdf, Exam_1_vB.pdf
│   ├── Exam_1_answer_sheet.pdf
│   ├── Exam_1_vA.html, Exam_1_vA.md, …
│   └── images/
├── 2-keys/                     what the Scan tab loads as the key
│   └── Exam_1_vA_key.csv, Exam_1_vB_key.csv
├── 3-scans/                    empty after a build; the scan PDF (or JPGs) goes here
│   └── Exam_1_scans.pdf
└── 4-results/                  what ExamScanner_outputs/ holds today, same contents
    ├── gradebook.xlsx, canvas_upload.csv, ALERT.txt, marked/, marked.pdf
    └── app_data/
```

Banks stay out of it. They are reused across exams and semesters, the config already points at them by absolute path, and copying them in would make two copies that drift. A bank folder can hold several exam folders, which is what the current build already makes; the change is that each exam folder now explains itself.

The roster stays out of it too. It is per course rather than per exam, it carries student names, and the roster guide already says to keep it with other student files rather than in a shared folder. The app should remember the last roster used and offer it again, rather than ask the user to file a copy in each exam.

Keys get their own stage, separate from the print files, because they are the one thing the next stage reads and today they sit among a dozen look-alike `Exam_1_vA.*` files. The HTML and markdown stay with the PDFs in `1-print/` because the HTML needs `images/` beside it and the markdown is a by-product of printing, not something the user loads. The config stays at the top of the exam folder because it describes the whole exam and because its name and place are how old and new folders are recognized.

`3-scans/` is created empty by the build so the user has an obvious place to drop the scanner's PDF. It also answers the JPG-mode hazard: a folder made only for scans cannot pick up `images/*.jpg` by accident.

`4-results/` is today's `ExamScanner_outputs/` under a stage name, with the same contents and the same `app_data/` split from the outputs cleanup (docs/dev/outputs-cleanup.md). The scanner decides where results go from where the scan sits: a scan inside `<exam>/3-scans/` writes to `<exam>/4-results/`; a scan in a subfolder of it (`3-scans/makeup/`) writes to the matching `4-results/makeup/`, so a makeup stack does not replace the main one; a scan anywhere else writes `ExamScanner_outputs/` beside itself exactly as today. That last case keeps working for scan-a-key exams, standard sheets, and anything built before this change.

A lab practical gets the same stages under `<Title>/` beside its source instead of `<Title>_practical/`: the printed materials in `1-print/`, an empty `3-scans/`, results in `4-results/`. There is no `2-keys/`, because the key is the source file and cannot move away from its images; the Scan tab's key dialog opens on the folder holding the source. Whether practicals should change at all is one of the open questions.

## Dialogs and defaults

The fix that matters most for "what do I load where" is that the app tracks a current exam folder and every dialog starts from it. The exam folder is set by whichever of these happens last: a build or reprint finishes, a config is loaded, a key is chosen from inside an exam folder (its `2-keys/` parent, or the folder holding an `.exam.json`), or scans are chosen from inside one. It is saved to `~/.pyexamkit_config.json` as `last_exam_folder` so the next launch starts there.

From it, the Scan tab's key dialog opens on `2-keys/`, the scans dialog on `3-scans/`, the Results tab's **Choose…** on the exam folder, and the roster dialog on the folder of the last roster (a separate saved `last_roster`, which the Scan tab also preloads, showing its file name). Each falls back to today's behavior when the folder does not exist, so an old-layout exam opens its dialogs on the exam folder itself.

The Scan tab also gains one optional shortcut: **Choose exam folder…**, which loads every key in `2-keys/` (or the `*_key.csv` files at the top of an old-layout folder) and, if `3-scans/` holds exactly one PDF, selects it. The separate key and scan pickers stay, since standard sheets and scanned keys have no exam folder. The Results tab's **Choose…** accepts the exam folder as well as the results folder, opening `4-results/` when it is there.

After a build, the log's last line names the next step in terms of these folders ("Scan the stack into Exam_1/3-scans/"), which is cheaper than any documentation.

## Old folders keep loading

Nothing about an old folder is moved by the app unless the user asks, and every reader accepts both shapes.

Keys are found wherever they are, since the key loader already looks only at the chosen file's own folder. Scans outside a `3-scans/` folder produce `ExamScanner_outputs/` as they always have. `results_model.open_folder` already accepts the results folder or its parent; it adds `4-results/` and `<exam>/4-results/` to the same fallback, and `why_empty` names both folder names when nothing is found. The config keeps its name and place, so **Load Config…** finds old and new exams the same way.

A rebuild or reprint into an old flat exam folder should keep writing flat, so one exam never ends up half in each layout. The build detects the old shape by a `*_key.csv` or `*_v?.html` at the top of the exam folder. `previous_build_files`, which deletes the old build before a replacing one, searches both the top of the folder and the stage folders, so switching layouts on a fresh build cannot leave a stale key behind (the reason that function exists).

For users who want an old folder tidied, a **Tidy exam folder…** command (a button beside Load Config, or a small CLI) can move it into the new shape: print files and `images/` into `1-print/`, keys into `2-keys/`, `ExamScanner_outputs/` into `4-results/`, and a scan PDF found at the top into `3-scans/`. It shows the list of moves first and does nothing until confirmed. Moving `ExamScanner_outputs/` is safe because nothing in it stores a path. Moving keys is safe because a results folder does not refer back to its key. The one thing it should fix while it is there is the config's saved output folder, which should be ignored on load in favor of the folder the config file actually sits in, so a moved or tidied exam reprints in place; that change is worth making even if nothing else here is.

## Code sites to change

`build_tab.py`: `build_folder`, `config_file` (unchanged), a new `stage_folder(exam, stage)` helper; `previous_build_files` to search the stage folders as well as the top; `_on_generate` to pass `1-print/` to `renderer.to_html`, `to_markdown`, `write_answer_sheets`, and `browser_pdf.print_all`, and `2-keys/` to `save_key`, to create an empty `3-scans/`, to keep the flat layout for an old folder, and to set the current exam folder; `_load_config_file` to set it and to derive the output folder from the config's location.

`exam_config.py`: `load_config` to return the config file's own parent's parent as the output folder (or prefer it when the saved one does not hold this config).

`renderer.py`: no change; it already writes into the folder it is given and puts `images/` beside the HTML. `exam_key_writer.save_key` and `answer_sheet` likewise take a path.

`scanner.py:155-166`: replace the fixed `self.path / 'ExamScanner_outputs'` with a call to a new `outputs.results_dir(scan_file)` that implements the `3-scans/` → `4-results/` rule and falls back to `ExamScanner_outputs/`. Everything below it already hangs off `self.outdir`.

`outputs.py`: add `results_dir` and the stage-folder names as constants next to `APP_DATA`. `artifact_dir` and `outdir_of` need no change, since they work from the results file's position.

`results_model.py:53` and `why_empty`: accept `4-results/` and an exam folder holding it; name both folder names in the message.

`gui.py`: an exam-folder attribute with a setter that saves `last_exam_folder`; `initialdir` on `_browse_key_file:607`, `button_browse_callback:730`, and `_browse_roster:615`; preload and save `last_roster`; the optional **Choose exam folder…** button; `gui.py:845` already opens the results tab on `scan.outdir`, so it follows the new folder for free.

`results_tab.py:433`: `initialdir` from the exam folder; new title "Choose the exam folder or its results folder".

`openQ.py:1894`, `:2091`, `:2351`, `:2957`: key editor and key builder dialogs open on `2-keys/` (save) and `3-scans/` (template image) of the current exam folder when there is one.

`practical_build.default_outdir` and `practical_tab._show_summary`: `<Title>/1-print/` beside the source, plus an empty `<Title>/3-scans/`; `practical_tab._browse_output` unchanged.

`ai_ocr.load_config`/`save_config`: no change in behavior; two new keys. The module name is now a misnomer for the app's settings file, which is a separate cleanup.

`tools/make_demo_data.py`: build the demo folders in the new shape (it places scans in `scans/` beside the build today, which is the closest thing to a precedent in the repo).

Docs: `docs/building-exams.md` (output folder section), `docs/scanning-and-grading.md` (where to put the PDF), `docs/outputs.md` (folder name, and that old scans keep `ExamScanner_outputs/`), `docs/results.md` (what **Choose…** accepts), `docs/lab-practicals.md`, and the README's walkthrough.

Tests: `test_build_tab_logic.py` (paths of build outputs, `previous_build_files` in both shapes), `test_results_model.py` and `test_results_tab.py` (opening both folder names), a new test for `outputs.results_dir`, and `test_practical_build.py` for the default folder. The test helpers that build `ExamScanner_outputs/` by hand can stay, since that folder name remains valid.

## Open questions for Brandon

Whether `3-scans/` should be created empty by the build, or only documented. Creating it is what makes the location obvious, but an empty folder in every exam is clutter for exams that are never scanned.

Whether to rename `ExamScanner_outputs/` to `4-results/` only inside an exam folder (this proposal) or everywhere. Everywhere is more consistent but changes what every existing user sees after their next scan of a loose PDF.

Whether practicals should change. Their current `<Title>_practical/` folder already holds only printed materials; the gain is only consistency with written exams.

Whether a makeup stack should be its own subfolder of `3-scans/` (this proposal) or a second PDF beside the first with results named after it. The subfolder rule is simpler to implement and to explain; a second PDF is what a user would do without reading anything.

Whether **Tidy exam folder…** is worth building, or old folders should simply stay as they are until their exams are retired.
