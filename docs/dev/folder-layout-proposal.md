# Exam folder layout: proposal

Implemented 2026-12-09, in `exam_folder.py` and the sites listed under "Code sites to change". Three things differ from the design below, all decided while building it. **New exam…** and **New practical…** were added at Brandon's request: each asks for a title and a place and makes the exam folder with its stage folders and a starter source (a question bank with one example of each common type, or a practical with two example stations, from `templates/`), plus, for a written exam, a config naming the bank so the tab is ready to build. A practical's key copy in `2-keys/` starts with a comment naming its source, and answers accepted while grading against the copy are written to both files (`practical.source_of`, `keyformat.save_key_file`), because the existing promise that next year's practical starts with this year's accepted answers would otherwise have been broken by the copy. And `tools/make_demo_data.py` still builds its demo folders flat, which every reader still accepts.

Written 2026-12-09. Revised the same day with Brandon's answers: the build creates an empty `3-scans/`, lab practicals get the same stage folders as written exams, and a makeup is a second PDF or JPG beside the first in `3-scans/`, not a subfolder. Revised again with two more: a **Tidy exam folder…** command is to be built, and a Canvas import leaves a grade unchanged when its cell is blank. Revised a third time: a scan outside an exam folder keeps the name `ExamScanner_outputs/`, but gets one subfolder per scan file inside it. Nothing remains open.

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

A lab practical follows a different path. Build Practical defaults its output folder to `<Title>_practical/` beside the source `.md` (`practical_build.default_outdir`, used by both the tab and the `practical_build.py` command line) and writes into it the form sheets, an optional combined stack of forms in dealing order, the placards, the setup guide and the instructor key PDF (`practical_build.build`). The source `.md` itself is the key the Scan tab loads (`scan_keys._practical`). Scans and results then follow the same rule as a written exam.

The rules that produce this shape are few. Build Exam writes everything into `<output folder>/<title>/` (`build_folder`). The scanner writes into `ExamScanner_outputs/` inside whatever folder holds the scan file (`scanner.py:155-157`), so two scans in one folder share one results folder and the second replaces the first's files and sets aside its edits. In JPG mode the scanner reads every `.jpg` in the chosen file's folder (`init_functions.filenames`), which is why the scanning guide asks for a folder holding nothing else; a PDF is split into `app_data/scanJPGs/` and read from there, so loose JPGs beside a PDF do not get into a PDF's scan. The Results tab opens `ExamScanner_outputs/` or the folder holding it (`results_model.open_folder:53`). The key loader takes one key and finds its sibling versions in the same folder (`scan_keys._siblings`). Nothing else is inferred from location.

The file dialogs mostly do not help. On Build Exam every dialog opens in the output folder or the last bank's folder (`build_tab._output_dir`, `_existing_dir`), which works. On the Scan tab, the key (`gui._browse_key_file:607`), scans (`gui.button_browse_callback:730`) and roster (`gui._browse_roster:615`) dialogs pass no `initialdir`, so they open wherever Tk last was. The Results tab's **Choose…** (`results_tab._choose:433`) passes none either. The key editor's and key builder's save dialogs (`openQ.py:2091`, `:2957`) and their template-image pickers (`openQ.py:1894`, `:2351`) pass none. The only setting that persists across launches is `~/.pyexamkit_config.json` (`ai_ocr.CONFIG_PATH`), which holds the API key and school settings; no folder is remembered.

Two facts constrain any move. The results folder is relocatable: `outputs.json` stores file names rather than paths, and no JSON in `app_data/` stores an absolute path, so `ExamScanner_outputs/` can be renamed or moved and still open. The config is not: `Exam_1.exam.json` stores absolute paths to the banks (needed, since banks live outside the exam) and to the *parent* output folder, which `load_config` puts back in the Output folder field; a reprint of a moved exam therefore writes to where the exam used to be.

## Proposed layout

The build folder becomes the exam folder, and everything about that exam lives inside it in numbered stage folders, so Finder lists them in the order they are used:

```
Exam_1/                         the exam folder (what Build Exam makes today)
├── Exam_1.exam.json            unchanged name and place: the exam's identity, and what Load Config opens
├── 1-print/                    what goes to the copier, and what it is made from
│   ├── Exam_1_vA.pdf, Exam_1_vB.pdf
│   ├── Exam_1_answer_sheet.pdf
│   ├── Exam_1_vA.html, Exam_1_vA.md, …
│   └── images/
├── 2-keys/                     what the Scan tab loads as the key
│   └── Exam_1_vA_key.csv, Exam_1_vB_key.csv
├── 3-scans/                    created empty by the build; every stack for this exam goes here
│   ├── Exam_1_scans.pdf
│   └── makeup.pdf              a makeup, or a single late sheet as makeup.jpg
└── 4-results/                  one folder per scan, named after it
    ├── Exam_1_scans/           what ExamScanner_outputs/ holds today, same contents
    │   ├── gradebook.xlsx, canvas_upload.csv, ALERT.txt, marked/, marked.pdf
    │   └── app_data/
    └── makeup/
```

Banks stay out of it. They are reused across exams and semesters, the config already points at them by absolute path, and copying them in would make two copies that drift. A bank folder can hold several exam folders, which is what the current build already makes; the change is that each exam folder now explains itself.

The roster stays out of it too. It is per course rather than per exam, it carries student names, and the roster guide already says to keep it with other student files rather than in a shared folder. The app should remember the last roster used and offer it again, rather than ask the user to file a copy in each exam.

Keys get their own stage, separate from the print files, because they are the one thing the next stage reads and today they sit among a dozen look-alike `Exam_1_vA.*` files. The HTML and markdown stay with the PDFs in `1-print/` because the HTML needs `images/` beside it and the markdown is a by-product of printing, not something the user loads. The config stays at the top of the exam folder because it describes the whole exam and because its name and place are how old and new folders are recognized.

The build creates `3-scans/` empty so the user has an obvious place to drop the scanner's output, and every stack for the exam goes there: the main scan, a makeup PDF, a single late sheet as a JPG.

### One results folder per scan

Because a makeup sits beside the main scan in `3-scans/`, the rule today (one results folder per scan folder) would have the makeup's scan overwrite the main scan's results. Results are therefore kept per scan file: a scan of `3-scans/<name>.pdf` writes `4-results/<name>/`, which holds exactly what `ExamScanner_outputs/` holds today. Rescanning the same file replaces its own results folder (and sets aside its edits, as now), and scanning a different file never touches another's.

Every scan gets its own subfolder, including the first and only one. The alternative, the first scan at the top of `4-results/` and later ones in subfolders, saves one folder level in the common case, but which scan is at the top would depend on scan order rather than on anything the user can see, and a top-level results folder with other results folders inside it would make `app_data/` and the makeup's folder siblings. Naming each results folder after its scan file makes the pairing visible in Finder: `3-scans/makeup.pdf` goes with `4-results/makeup/`.

### Scans outside an exam folder

A scan anywhere other than inside an exam's `3-scans/` (a PDF on the desktop, a standard sheet with a scanned key, an exam built before this change) still writes to `ExamScanner_outputs/` beside itself, keeping the name users already know. It gets the same per-scan split as `4-results/`: a scan of `Exam_2_scans.pdf` writes `ExamScanner_outputs/Exam_2_scans/`, so two loose scans in one folder no longer overwrite each other's results, which they do today. In JPG mode outside `3-scans/`, choosing one JPG still reads its whole folder, so that results folder is named after the folder holding the JPGs.

An `ExamScanner_outputs/` that already holds an old run's results at its top (an `app_data/` directly inside it) keeps being written that way: rescanning in that folder replaces the old results in place, as today, rather than starting a subfolder next to them, so no results folder is ever half in each shape. **Tidy exam folder…** converts one (below).

The rule for every scan is then the same: one results folder per scan file, named after it, inside `4-results/` when the scan is in an exam and inside `ExamScanner_outputs/` when it is not.

### JPG scans in a shared scans folder

JPG mode conflicts with this, since today choosing one JPG reads every JPG in its folder: a loose `makeup.jpg` beside `Exam_1_scans.pdf` would be fine when scanning the PDF (a PDF is read from its own extracted images), but scanning `makeup.jpg` would also pick up every other JPG in `3-scans/`, including a second makeup.

Inside an exam's `3-scans/`, the scan is therefore exactly the files chosen. The scans dialog allows several files to be selected; one PDF is a stack as now, one JPG is a one-sheet stack (or one student, for a multi-page sheet), and several JPGs selected together are one stack in name order. The results folder is named after the PDF, or after the first JPG chosen. A stack of many JPGs that should stay together can also go in its own subfolder, `3-scans/makeup/`, and be selected there; its results go to `4-results/makeup/` by the same naming rule (the folder's name when every JPG in it was chosen). Outside `3-scans/`, choosing one JPG still reads its whole folder, so the scanning guide's existing instructions stay true for loose scans.

### Opening several scans in the Results tab

**Choose…** on the Results tab accepts the exam folder, `4-results/`, or one scan's results folder. When it finds more than one scan's results, it opens the most recently scanned and adds a **Scan** selector above the views listing them by name, so the main exam and a makeup are one click apart. After a scan, the tab opens that scan's own results, as it does now through `scan.outdir`.

Each scan keeps its own edits, gradebook and Canvas file; this proposal does not merge them. Each scan's `canvas_upload.csv` is imported on its own, a makeup's after the main one. Brandon confirmed that a Canvas import leaves a grade unchanged when its cell in the file is blank. A makeup's file lists only the makeup's students, so the main scan's students have no row in it at all; the docs should tell the user that importing it leaves everyone else's grade as it was, and the first real makeup import is the check that a missing row behaves like a blank cell. The cost of keeping them separate is that a key fix, a credited or dropped question, or a curve made on the main scan does not carry to the makeup, and the makeup is a small stack where a class-wide adjustment matters most. A later change could offer, when a key-level edit is made and other scans of the same exam exist, to apply it to them too; that is a Results-tab feature rather than part of the layout, and it is listed below as follow-on work rather than designed here.

### Lab practicals

A practical gets the same exam folder and the same four stages, built beside its source file as `<Title>/` instead of `<Title>_practical/`:

```
Practical_3/
├── 1-print/        Practical_3_form_AB.pdf, …, _all_forms_24_students.pdf, _placards.pdf, _setup_guide.pdf
├── 2-keys/         Practical_3_key.md (copied from the source by the build), Practical_3_instructor_key.pdf
├── 3-scans/        created empty
└── 4-results/      one folder per scan, as above
```

The source file is the practical's equivalent of a bank: it is written by hand, its `image:` lines point at images beside it, and it may be reused next semester. It stays where it was written, as banks do. The build copies it into `2-keys/` as `<Title>_key.md`, and that copy is what the Scan tab loads. The copy does not need the images: `practical.load` keeps `image:` paths as text and never opens them, and grading reads only the stations, questions, answers and forms. The copy also matches the written exam's behavior, where editing a bank after a build does not change the printed exam's key; today a practical's source edited after printing silently changes the key a later scan grades against. A key mistake found after printing is fixed on the Results tab, or in `2-keys/`, as for a written exam; the source is for the next time the practical is given.

The instructor key PDF goes in `2-keys/` beside the key it renders, so a person looking for "the key" finds both, while `1-print/` holds only what goes to students and stations. A written exam has no instructor key PDF, so there is no conflict with its `2-keys/`. A practical has no `.exam.json`; its exam folder is recognized by its stage folders (below).

## Dialogs and defaults

The fix that matters most for "what do I load where" is that the app tracks a current exam folder and every dialog starts from it. A folder counts as an exam folder when it holds a `*.exam.json` or a `2-keys/` or `3-scans/` folder, which covers written exams, practicals, and old written exams alike. The current exam folder is set by whichever of these happens last: a build, reprint, or practical build finishes; a config is loaded; a key is chosen from inside an exam folder; or scans are chosen from inside one. It is saved to `~/.pyexamkit_config.json` as `last_exam_folder` so the next launch starts there.

From it, the Scan tab's key dialog opens on `2-keys/`, the scans dialog on `3-scans/`, the Results tab's **Choose…** on the exam folder, and the roster dialog on the folder of the last roster (a separate saved `last_roster`, which the Scan tab also preloads, showing its file name). Each falls back to today's behavior when the folder does not exist, so an old-layout exam opens its dialogs on the exam folder itself.

The Scan tab also gains one optional shortcut: **Choose exam folder…**, which loads every key in `2-keys/` (the `*_key.csv` files, or a practical's `*_key.md`; for an old-layout folder, the `*_key.csv` files at its top) and, if `3-scans/` holds exactly one PDF with no results folder yet, selects it. With several scans it opens the scans dialog on `3-scans/` instead of guessing. The separate key and scan pickers stay, since standard sheets and scanned keys have no exam folder.

After a build, the log's last line names the next step in terms of these folders ("Scan the stack into Exam_1/3-scans/"), which is cheaper than any documentation.

## Old folders keep loading

Nothing about an old folder is moved by the app unless the user asks, and every reader accepts both shapes.

Keys are found wherever they are, since the key loader already looks only at the chosen file's own folder, and a practical's source still loads as its key from wherever it sits. Scans outside a `3-scans/` folder still produce `ExamScanner_outputs/`, and an old flat one keeps being written flat. `results_model.open_folder` already accepts the results folder or its parent; it adds `ExamScanner_outputs/<scan>/`, `4-results/<scan>/`, `4-results/`, and an exam folder to the same fallback, treats an `ExamScanner_outputs/` holding per-scan subfolders the way it treats `4-results/` (newest scan opened, the others in the **Scan** selector), and `why_empty` names both folder names when nothing is found. The config keeps its name and place, so **Load Config…** finds old and new exams the same way.

A rebuild or reprint into an old flat exam folder should keep writing flat, so one exam never ends up half in each layout. The build detects the old shape by a `*_key.csv` or `*_v?.html` at the top of the exam folder. `previous_build_files`, which deletes the old build before a replacing one, searches both the top of the folder and the stage folders, so switching layouts on a fresh build cannot leave a stale key behind (the reason that function exists). An old `<Title>_practical/` folder is left alone; a rebuild of that practical writes the new `<Title>/` folder beside it, and the log says the old folder can be deleted.

Old folders can also be converted, with the **Tidy exam folder…** command described next. Tidying is never required.

Separately, the config's saved output folder should be ignored on load in favor of the folder the config file actually sits in, so a moved exam reprints in place. That is a bug today, and worth fixing even if nothing else here is.

## Tidy exam folder

**Tidy exam folder…** moves an old-layout exam into the new shape. It sits beside **Load Config…** on Build Exam and beside **Build Practical** on that tab, and it is also a command line, `python exam_folder.py tidy <folder>`, which prints the plan and moves nothing without `--yes`. It always works in two steps: it lists every move it would make, and everything it found but will not move, and only a confirmation carries out the list.

For a written exam the user chooses the exam folder (the one holding `<Title>.exam.json`). Inside it, the HTML, PDF and markdown of each version, the answer sheets and `images/` go to `1-print/`; the `*_key.csv` files go to `2-keys/`; and `3-scans/` and `4-results/` are created. In the old layout the scan and `ExamScanner_outputs/` are not inside the exam folder at all but beside it, in the folder the banks live in, and several exams can share that folder. Tidy therefore looks in the parent folder too, and moves an `ExamScanner_outputs/` only when it can tell which exam it belongs to: its `results*_grading.json` records the title of the key it was graded against (`grade_functions.py:186`), and a match with the config's title claims it. The results folder becomes `4-results/<scan name>/`, named after the one scan PDF beside it when there is exactly one, else `4-results/<Title>/`, and that PDF goes to `3-scans/`. An outputs folder with no recorded title (a scan from before titles were recorded) or a title that matches more than one exam is listed as not moved, with the reason, for the user to move by hand. Roster files are never moved.

For a practical the user chooses the old `<Title>_practical/` folder. Tidy renames it to `<Title>/`, moves the form sheets, combined stack, placards and setup guide to `1-print/` and the instructor key PDF to `2-keys/`, and finds the source to copy as `2-keys/<Title>_key.md`: the `.md` beside the folder whose practical title matches. When none matches, the plan says so and the key copy is skipped, and the source keeps working as the key wherever it is. A scan and `ExamScanner_outputs/` beside the folder are claimed the same way as for a written exam.

Tidy also accepts a flat `ExamScanner_outputs/` on its own, for loose scans: it moves the old results into `ExamScanner_outputs/<scan name>/`, named after the one scan PDF beside it when there is exactly one, and otherwise asks for the name.

Tidying is safe to undo and to interrupt. Nothing is deleted or overwritten: a move whose destination exists is listed as a conflict and skipped. Before moving anything it checks that every file can be moved (a gradebook open in Excel on Windows cannot), and stops with nothing moved if one cannot. Each move is appended to `tidy_log.txt` at the top of the exam folder as it happens, from and to, so a tidy stopped halfway can be finished by running it again and undone by hand from the log. The config's saved output folder is not rewritten, because the load-time fix above makes it irrelevant. Moving `ExamScanner_outputs/` is safe because nothing in it stores a path, and moving keys is safe because a results folder does not refer back to its key.

## Code sites to change

`build_tab.py`: `build_folder`, `config_file` (unchanged), a new `stage_folder(exam, stage)` helper; `previous_build_files` to search the stage folders as well as the top; `_on_generate` to pass `1-print/` to `renderer.to_html`, `to_markdown`, `write_answer_sheets`, and `browser_pdf.print_all`, and `2-keys/` to `save_key`, to create an empty `3-scans/`, to keep the flat layout for an old folder, and to set the current exam folder; `_load_config_file` to set it and to derive the output folder from the config's location.

`exam_config.py`: `load_config` to return the config file's own parent's parent as the output folder (or prefer it when the saved one does not hold this config).

`renderer.py`: no change; it already writes into the folder it is given and puts `images/` beside the HTML. `exam_key_writer.save_key` and `answer_sheet` likewise take a path.

`outputs.py`: the stage-folder names as constants next to `APP_DATA`, and a new `results_dir(scan_files)` that returns `<exam>/4-results/<name>/` for a scan inside an exam's `3-scans/` (named after the PDF, the first JPG, or a wholly chosen subfolder) and `ExamScanner_outputs/<name>/` beside the scan otherwise (named after the PDF, the chosen JPGs' folder when one JPG brought in the whole folder, or the first JPG chosen), except that an `ExamScanner_outputs/` with `app_data/` at its top is returned as it is, flat. `artifact_dir` and `outdir_of` need no change, since they work from the results file's position. A `scan_results(folder)` helper lists the per-scan results folders under an exam folder, `4-results/` or `ExamScanner_outputs/`, newest first, for the Results tab.

`scanner.py:155-166`: take the scan as a list of files, and replace the fixed `self.path / 'ExamScanner_outputs'` with `outputs.results_dir(...)`. Everything below it already hangs off `self.outdir`. The `reuse_aligned` path reads `aligned/` from the same results folder, so it follows for free.

`init_functions.filenames`: accept an explicit list of JPGs and use exactly those; keep the read-the-whole-folder behavior when given one JPG outside an exam's `3-scans/`.

`gui.py`: an exam-folder attribute with a setter that saves `last_exam_folder`; `initialdir` on `_browse_key_file:607`, `button_browse_callback:730`, and `_browse_roster:615`; `button_browse_callback` to allow several files (`askopenfilenames`) and show "3 JPGs" or the PDF's page count; preload and save `last_roster`; the optional **Choose exam folder…** button; `gui.py:845` already opens the Results tab on `scan.outdir`, so it follows the per-scan folder for free.

`results_model.py:53` and `why_empty`: accept `4-results/<scan>/`, `4-results/`, and an exam folder; with several scans found, open the newest and return the list. `results_tab.py`: the **Scan** selector when the list has more than one entry; `_choose:433` gets `initialdir` from the exam folder and the title "Choose the exam folder or a results folder".

`openQ.py:1894`, `:2091`, `:2351`, `:2957`: key editor and key builder dialogs open on `2-keys/` (save) and `3-scans/` (template image) of the current exam folder when there is one.

`practical_build.py`: `default_outdir` to return `<source folder>/<Title>/`; `build` to write form sheets, the combined stack, placards and setup guide to `1-print/`, the instructor key PDF and a copy of the source as `<Title>_key.md` to `2-keys/`, and to create `3-scans/`; the `-o` option names the exam folder. `practical_tab._show_summary` takes the new default, and `_on_build` sets the current exam folder.

`exam_folder.py` (new): the stage names, `is_exam_folder`, and the tidy command as `plan_tidy(folder) -> Plan` (moves, conflicts, things not moved with reasons) and `apply_tidy(plan)`, which checks every move first and writes `tidy_log.txt`; a `main()` for the command line. The stage-name constants could live here rather than in `outputs.py`, with `outputs.results_dir` importing them. `build_tab.py` and `practical_tab.py` each get a **Tidy exam folder…** button that chooses a folder, shows the plan in a dialog, and applies it on confirmation.

`ai_ocr.load_config`/`save_config`: no change in behavior; two new keys. The module name is now a misnomer for the app's settings file, which is a separate cleanup.

`tools/make_demo_data.py` and `tools/make_practical_test_stack.py`: build the demo folders in the new shape, with scans written into `3-scans/` (the demo already puts scans in a `scans/` folder beside the build, the closest precedent in the repo).

Docs: `docs/building-exams.md` (output folder section), `docs/scanning-and-grading.md` (where to put the PDF, makeups beside it, choosing several JPGs), `docs/outputs.md` (folder names, one subfolder per scan in both, and that an old flat `ExamScanner_outputs/` stays flat until tidied), `docs/results.md` (what **Choose…** accepts, the Scan selector), `docs/lab-practicals.md` (the new folder, and that the key is the copy in `2-keys/`), a short section on tidying an old exam folder in `docs/building-exams.md`, and the README's walkthrough.

Tests: `test_build_tab_logic.py` (paths of build outputs, `previous_build_files` in both shapes), `test_results_model.py` and `test_results_tab.py` (opening every accepted folder, several scans), new tests for `outputs.results_dir` (PDF, single JPG, chosen JPGs, chosen subfolder, a loose PDF, a loose JPG folder, an old flat `ExamScanner_outputs/`) and for `init_functions.filenames` with a list, `test_exam_folder.py` for tidy (a flat written exam with its outputs beside it, two exams sharing a parent, an outputs folder with no title, a practical with and without a matching source, a conflict, a file that cannot be moved leaving everything in place, rerunning after a partial tidy, a flat `ExamScanner_outputs/` on its own), `test_practical_build.py` for the stage folders and the key copy, and `test_practical_scan.py` for scanning against the copy. The test helpers that build a flat `ExamScanner_outputs/` by hand can stay, since a flat folder still opens; they now also stand for the old shape.

Follow-on, not part of this change: offering to carry a key-level edit (key fix, credit, drop, points added) from one scan to the other scans of the same exam.

## 0-source/ (2026-12-09)

Tidying the BIOL 206 final showed the first build's blind spot. It assumed every source was a shared bank, kept outside any exam because several exams draw from it, so a build wrote `<output folder>/<Title>/` and the output folder defaulted to the source's folder. For an exam built from one file written for it alone (`source_mode: "exact"`), that left the source outside its exam and nested every exam twice: `FinalExam/` held the source, its four images and a `Final_Exam/` with the stages.

Brandon chose a fifth stage, `0-source/`, for a source written for one exam, with the images it names. A source there decides the exam folder: `build_tab.build_folder` returns the folder holding `0-source/` (`exam_folder.exam_of_source`), so no nested `<Title>/` is made. The config stores paths inside its own folder relative to itself (`exam_config._stored`, `_restored`), for the exact file, pool files, and each recorded version's and question's `source_folder`, which a reprint uses to find images; paths elsewhere stay absolute, and older configs load unchanged. A practical's key copy names a source in the same exam as `../0-source/<file>`, so the link that sends accepted answers back survives a move. New exam and New practical put their starter in `0-source/`. Shared banks keep their place outside, as designed.

Tidy (`_plan_source`) moves an exact-mode source and the images it names (found by parsing it) into `0-source/` when the source sits at the exam folder's top or in the folder holding it, unless another config builds from the same file. When it sat in the folder holding the exam and no other exam is there, the exam folder's contents move up into that folder (`Plan.lift`), which becomes the exam folder; other items there are listed and left. The config is repointed last, at its final place (`_repoint`). Hidden files present in both folders (macOS's `.DS_Store`, found on the first dry run against the real final) do not block the move; the inner one is dropped. Tidy accepts the folder holding the exam as well as the exam folder.

A practical's source written beside an old `<Title>_practical/` is not moved into `0-source/` by Tidy yet; only new practicals start there.
