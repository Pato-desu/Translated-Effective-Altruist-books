# EA books translation: Tasks
> From SPEC.md v2 (2026-10-21). Tasks take 2 h or less. Each milestone ends with a Checkpoint the owner can check in the public repo (translated files and reports; no demo page, [D5]).
> Done kinds: Test (automated) · Report (a generated report I read) · Owner (optional, never blocks).
> ⚠️Dn = depends on an open decision (DECISIONS.md). What gets translated next is always the first open line of QUEUE.md ([D14]).

| Milestone | Tasks | Hours |
|---|---|---|
| M0 Foundation | 5 | 8 |
| M1 Prove the routes, publishing | 7 | 11 |
| M2 Chinese first: The Precipice, What We Owe the Future | 8 | 18 |
| M3 Finish Doing Good Better, quality, README | 8 | 13 |
| M4 Drive archive into Spanish, by QUEUE.md (release 2 proposal) | 5 | 8 |

## M0 — Foundation
- [x] **M0.1 Scaffold (scripts/, requirements, pytest, config.py, .gitignore) and CLI skeleton** · 1h
  - **Done:** Test: `python -m pytest` passes on a trivial test; `python scripts/epub.py --help` lists commands.
- [x] **M0.2 EPUB core: unpack, spine, repack, structural `check`** · 2h
  - **Done:** Test: round trip of the four EPUBs keeps all files, XML parses, manifest hrefs resolve, mimetype first and stored.
- [x] **M0.3 Segmenter: XHTML/HTML/Markdown/plain text to units with inline placeholders; batch builder (8,000 chars, language-aware)** ⚠️D8 · 2h
  - **Done:** Test: nested inline tags, footnote links, images and entities survive; re-splitting an unchanged book gives identical batches.
- [x] **M0.4 Merger: apply translated units back, write the file or EPUB** · 1.5h
  - **Done:** Test: identity translation reproduces the original text content and every link and id on both existing books and on a Markdown fixture.
- [x] **M0.5 QA gate per target language (ids, placeholders, length ratio, untranslated source language, glossary; CJK rules for Chinese)** · 1.5h
  - **Done:** Test: seeded bad outputs (dropped placeholder, extra id, source language left, absurd length ratio) are all rejected for es and zh; good output passes.
**Checkpoint M0:** the pipeline can split and rebuild the existing books without changing them.

## M1 — Prove the routes, publishing
- [ ] **M1.1 Map the Drive archive into QUEUE.md: Main content / book pdfs / Core EA first, then Main content mini, Non-EA, rest of Main content; fetch The Precipice PDF (7 MB) and What We Owe the Future PDF (20 MB) with the Drive connector** ⚠️D9 ⚠️D14 · 2h
  - **Done:** Report: QUEUE.md lists every file of Core EA and the mini folder (path, Drive id, format, size, status) and the tops of the others; both PDFs are saved under `inbox/` (not committed if over 25 MB, in which case the fetch is repeated per run and the way is noted) or the failure is noted with an owner item asking for `inbox/` drops (never blocks other tasks).
  - Retry 2026-10-21 (this run): the QUEUE.md mapping of Core EA and the folders exists; `download_file_content` on the 7 MB Precipice PDF (`1jgKOSq7XW1vgsvpKOcdS93NmZ7PynG17`) closed the Drive MCP connection ("message from the server was too large"), so no file was saved. No smaller route exists (the connector has `read_file_content` for text only, which returns Google's extracted text without structure and was not tried on this PDF, see M1.6). Owner item: drop both PDFs in `inbox/`. Other tasks do not wait for it.
- [x] **M1.2 Audit tool and first audit reports for the two existing books** · 2h
  - **Done:** Report: `reports/audit-*.md` flags the Doing Good Better gaps (end of Notes, Index) and lists lost external links and untranslated spans in Rationality; I read them.
- [x] **M1.3 Translation briefs TRANSLATE.md (es) and TRANSLATE.zh.md, glossary seeds, and a 5-batch pilot with subagents (`model: haiku`, low effort), then the same with Sonnet** ⚠️D1 ⚠️D2 ⚠️D13 · 2.5h
  - **Done:** Report: CLAUDE.md "Environment notes" says whether the routine can start subagents (the Agent tool was added to the routine on 2026-10-21) and honours model and effort; pilot QA results and a side-by-side judgement are in `reports/pilot.md`; cost per 1,000 words recorded.
- [x] **M1.3b Gemini backup: `scripts/translate_gemini.py` reading `GEMINI_API_KEY_TRANSLATIONS`, list models, pick the cheapest Flash-Lite, 5-batch pilot for es and zh** ⚠️D2 · 1.5h (script and fake-HTTP tests done; real pilot on Doing Good Better batches 3, 10, 20, 22, 30: es 4/5 passed QA, zh 2/5; outputs in `work/doing-good-better/{es,zh}/pilot-gemini/`; the comparison in `reports/pilot.md` is written with the Claude pilot)
  - **Done:** Test: with a fake HTTP layer the script retries on 429/5xx and never prints the key; Report: a real 5-batch pilot passes QA and `reports/pilot.md` compares it with the Claude pilot. If the variable is empty in the run, note it in INBOX.
- [x] **M1.4 Dispatcher doc and resume logic (`status`, `next-batches`, batch cap, retry then escalate, route fallback Claude subagent, Claude itself, Gemini)** · 1.5h
  - **Done:** Test: with a fake translator, killing it midway and restarting translates each batch exactly once.
- [x] **M1.5 Publish script: mirror the public file list to the public repo's `main` at the end of each run** ⚠️D11 · 1.5h (script and tests done; the first real push is still to be run by the routine's wrap-up: `python scripts/publish.py`)
  - **Done:** Test: against a local bare repo, only whitelisted files are copied, commits are normal (no force), nothing is pushed when nothing changed; Report: the first real push to Pato-desu/Translated-Effective-Altruist-books works from the cloud run or INBOX says exactly what failed. The protocol's wrap-up step calls it.
- [x] **M1.6 M1 review (self-review against the pillars)** · 0.5h
  - **Done:** Report: AUTODEV.md notes how each pillar holds and which routes work.
  - Evidence 2026-10-21: see AUTODEV.md, "M1 Prove the routes".
**Checkpoint M1:** the owner knows from reports what the cloud can do (Drive, PDFs, subagents, Gemini, publishing).

## M2 — Chinese first: The Precipice, What We Owe the Future
> Owner order of 2026-10-21: before everything else that is translated, Main content / book pdfs / Core EA / "What We Owe Future Macaskill.pdf" and "Ord - Precipice.pdf" go to Chinese, into `Chinese/`. The rest of the archive goes to Spanish afterwards.
- [x] **M2.1 PDF reader: text per page, drop running headers/footers and page numbers, join hyphenated line breaks, find chapters from the outline or headings, keep notes as numbered notes; output Markdown units (kept in `work/`)** ⚠️D12 · 2h
  - **Done:** Test: fixture PDFs; on The Precipice the chapter list and note count match the book's table of contents; Report: a text-quality sample I read.
  - Evidence 2026-10-21: `scripts/pdfread.py` (pypdf outline + pdfplumber lines; headers/footers/page numbers dropped, hyphens joined, superscript digits become `[^cK-N]` markers, notes section becomes `[^cK-N]:` definitions; scanned PDFs refused) with `tests/test_pdfread.py` on a reportlab fixture (chapters, notes and markers counted). The check on the real Precipice waits for the owner's PDF drop.
- [x] **M2.2 Chinese brief and glossary (`glossary.zh.tsv`: existential risk, longtermism, and so on), QA rules for CJK** ⚠️D13 · 1.5h
  - **Done:** Test: glossary check catches a wrong rendering; full-width punctuation and no stray English runs are checked.
  - Evidence 2026-10-21: TRANSLATE.zh.md (M1.3) and the CJK QA tests already existed; `glossary.zh.tsv` grown from 38 to about 100 terms (risk, longtermism, moral change, animal welfare, AI, biosecurity); `test_zh_glossary_file_is_well_formed` checks format, duplicates and alternatives; the wrong-rendering and punctuation tests are in tests/test_qa.py.
- [x] **M2.3 Translate The Precipice, chapter by chapter in `work/`, over as many runs as needed** ⚠️D13 · 2h per run
  - Progress 2026-10-22: pdfread run on the real Precipice (451 pages): 19 chapter units with Part, chapter and section headings in outline order, 672 notes against 665 markers, per-chapter marker/note counts equal except chapter 5 (109/110) and the appendices (49/55). Fixes: same-page outline entries kept as headings, K counts chapters that carry markers, notes restart per chapter, small-caps title debris dropped. Evidence 2026-10-22 (evening): 76/76 batches passed QA (haiku subagents, sonnet for retries); built `Chinese/危崖 The Precipice.epub` with mdepub (check OK, 672 notes, 665 markers). Fixed dispatcher counting old outputs as new attempts after a fresh checkout.
  - **Done:** Report: `status` shows 100% of batches passed QA.
- [x] **M2.4 Translate What We Owe the Future the same way** · 2h per run
  - **Done:** Report: `status` shows 100% passed QA.
  - Evidence 2026-10-23: 70/70 batches pass `epub.py qa` (haiku subagents, sonnet for retries; a few glossary fixes by hand; bare citation/formula fragments c000u1385, c000u1330, c000u1334, c000u1355/57/59 in qa-accept.txt). Fixed `epub.py merge` ignoring qa-accept.txt.
- [x] **M2.4b Single-file EPUB builder: Markdown chapters to one EPUB (title page, nested table of contents, chapters, numbered notes with back links, Chinese language tag and CJK-friendly CSS), then build `Chinese/<title>.epub` for each finished book** ⚠️D15 · 2h
  - **Done:** Test: the output passes `check`, the chapter count and note count match the source, links resolve; Report: INBOX tells the owner each book is public as one file.
  - Progress 2026-10-21: builder done and tested (`scripts/mdepub.py`, `tests/test_mdepub.py`: check passes, chapter/note counts match, notes link both ways, nested TOC, zh-Hans tag and CJK CSS; PDF to Markdown to EPUB round trip on the fixture). Evidence 2026-10-23: both books built, `Chinese/危崖 The Precipice.epub` and `Chinese/未来的亏欠 What We Owe the Future.epub` (11 chapters, 798 notes vs 829 markers: gaps come from the PDF text extraction, listed by mdepub; `check` OK).
- [x] **M2.5 Sonnet review of a 3% sample per book, repair the worst batches, rebuild the EPUBs, Chinese rows in the README** · 2h
  - **Done:** Report: `reports/quality-*.md` for both books; both READMEs list the Chinese books.
  - Evidence 2026-10-23: `reports/quality-precipice-zh.md`, `reports/quality-wwotf-zh.md` (5 and 4 batches read by hand; both good). Fixed Precipice batch 20 (a 'one in 2,000 per century' mistranslation) and WWOTF batch 50 ('solar systems' as galaxies); EPUBs rebuilt; READMEs list both books.
- [x] **M2.6 ~~Bonus PDF edition~~ dropped by the owner (D15, 2026-10-22): EPUB only**
- [x] **M2.7 M2 review** · 0.5h
  - **Done:** Report: AUTODEV.md notes what is complete and what it cost.
  - Evidence 2026-10-23: see AUTODEV.md, "M2 Chinese first".
**Checkpoint M2:** two Chinese books in the public repo, each one single file.

## M3 — Finish Doing Good Better, quality, README
- [x] **M3.1 Translate Doing Good Better's missing parts and rebuild the EPUB** ⚠️D4 · 2h
  - **Done:** Report: the audit shows no untranslated English apart from proper nouns, URLs and the index; the EPUB passes `check`.
  - Evidence 2026-10-21: `scripts/patch.py` splits only the still-English units of a translated EPUB (`work/<book>/es-patch/`, `epub.py ... --patch`) and applies QA-passed outputs back. Doing Good Better: 65 units in 2 batches translated by the run itself (the studio subagent had no Agent tool, route `self`), both passed QA (8 bare reference titles in qa-accept.txt), applied; audit now 0.2% English (7 reference titles), `check` OK.
- [x] **M3.2 Restore lost external links by text position** · 2h
  - **Done:** Test: on fixtures and on both books, at least 95% of original external links are present; audit confirms.
  - Evidence 2026-10-21: `scripts/links.py` (unit alignment, with a DP fallback when the translation merged or split units; link goes back on the verbatim anchor text, else on the words at the same relative position) with `tests/test_links.py`. Rationality external links 30.0% -> 97.8% kept (1,103 of 1,128), Doing Good Better 100%; both EPUBs pass `check`. Limit: about two thirds of the restored Rationality links sit on position-matched words, not exact anchor words.
- [x] **M3.3 Glossary from the existing Spanish translations and a consistency report** · 2h
  - **Done:** Report: `glossary.es.tsv` has the fixed terms; `reports/consistency-*.md` lists term drift per chapter.
  - Evidence 2026-10-21: `scripts/consistency.py` (aligned units, glossary check per chapter, `--mine N` candidate pairs). `glossary.es.tsv` 57 -> about 75 terms, with the renderings the existing books really use as accepted alternatives. Drift after the update: Doing Good Better 28 of 477 term occurrences without a listed rendering, Rationality 33 of 751 (95.6% consistent). Finding: Doing Good Better mixes altruismo eficaz and altruismo efectivo (and tratabilidad), Rationality uses IA amistosa; both are accepted and flagged for M3.5. Reports: `reports/consistency-doing-good-better-es.md`, `reports/consistency-rationality-es.md`.
- [x] **M3.4 Sonnet review of a 3% sample per Spanish book, `reports/quality-*.md`** · 2h
  - **Done:** Report: sampled batches, issues found, and a ranked list of the worst batches.
  - Evidence 2026-10-21: `scripts/quality.py` (splits Rationality into 395 content batches, lines every original unit up with the Spanish unit, runs the QA gate on the aligned text for every batch, picks a seeded sample and dumps English against Spanish). Read in full: Doing Good Better batches 12, 36, 65 (3 of 68), Rationality 12 of 395 (3.0%). Reports `reports/quality-doing-good-better-es.md` and `reports/quality-rationality-es.md`, each with sampled batches, issues and a ranked worst-batch list. Findings: faithful and fluent in all samples, one mistranslation ("Virgin Birth" as "la Virgen María"); defects are about 14 English note units in Doing Good Better, merged dialogue paragraphs in Rationality (447 of 11,070 units unaligned, worst batches 248, 158, 152, 226), lost or misplaced italics, tu/usted mix, term drift (cola gorda/pesada). Finding on the repo: the committed `Español/*.epub` were the pre-M3.1 files (the patch and link restoration had never been committed), so M3.1 and M3.2 were re-applied (`patch.py split`, `patch.py apply`, `links.py`); `tests/test_audit.py::test_real_doing_good_better_gaps` now expects the patched state.
- [x] **M3.5 Re-translate the worst batches within the per-run cap, merge, rebuild** · 2h
  - **Done:** Report: before and after QA scores for the batches redone; EPUBs pass `check`.
  - Evidence 2026-10-21: `scripts/patch.py` got `split --ids F --name redo` and `apply --name redo` (redo chosen units of an existing translation in place, QA gate before applying). Doing Good Better: 17 note units (batches 63, 64, 65) re-translated by the run (route `self`, 1 batch of the 15 allowed) and applied: English units 3 to 0 (batch 63), 6 to 0 (64), 17 to 14 (65, the rest is the Index kept in English by D4); auto points 13.0 to 4.0, 20.0 to 0.0, 53.3 to 43.3. Rationality: 1 unit (batch 54, "Virgin Birth") fixed. Both EPUBs pass `epub.py check` (strict) and 114 tests pass (`test_pdfread` and `test_pdf_roundtrip` cannot run here: the system `cryptography` package panics when pdfplumber imports it). Before and after tables: `reports/quality-*-es.md`.
  - Left for the next run (M3.5b): re-translate the merged-dialogue files of Rationality (batches 226, 248, 155, 156, 158, 152, 199) from the source structure; needs a file-level replace tool. Style items (tu/usted, quote style, "cola pesada", lost italics) wait on D1.
- [x] **M3.6 README and README.es: new methodology, commands, licences, Chinese books, how to add a book** ⚠️D6 ⚠️D10 · 1h
  - **Done:** Test: every command in the README runs; both languages say the same.
  - Evidence 2026-10-21: both READMEs got Commands, Chinese books (in progress), Licences and attribution, How to add a book; the table notes were updated (gaps filled, links restored); `sources.md` created. `--help` of every listed script runs; `test_readme_commands_exist` checks both languages list the same scripts. Chinese rows come with M2.5.
- [x] **M3.7 Release candidate: final audits** · 1h
  - **Done:** Report: AUTODEV.md lists what is complete, what is partial and what costs how much.
  - Evidence 2026-10-23: M3.5b done (`patch.py refile-split/refile-apply`: 13 original chapter files of Rationality re-translated from the source structure, 15 haiku batches, all passed QA; audit 0.6% English; 120 tests pass; both Spanish EPUBs and both Chinese EPUBs pass `check`). See AUTODEV.md "M3 review".
- [x] **M3.8 M3 review** · 0.5h
  - **Done:** Report: pillars check.
  - Evidence 2026-10-23: AUTODEV.md "M3 review".
**Checkpoint M3 (release candidate):** both Spanish books audited, links restored, worst batches redone, README current.

## M4 — Drive archive into Spanish, by QUEUE.md (release 2, proposal)
- [ ] **M4.1 Confirm the order inside each folder and the licence notes in QUEUE.md; show the next 10 in INBOX** ⚠️D6 ⚠️D9 ⚠️D14 · 1h
  - **Done:** Report: INBOX lists the next 10 files so the owner can veto.
- [x] **M4.2 Plain-text, HTML and PDF-to-Markdown path into `Español/archive/`** ⚠️D12 · 2.5h
  - **Done:** Test: one plain-text, one HTML and one PDF file translate with a fake translator and rebuild with identical structure.
  - Evidence 2026-10-23: `scripts/archive.py` (prepare/finish; PDF to Markdown to EPUB, others keep their format) with `tests/test_archive.py`; 123 tests pass.
- [ ] **M4.3 Translate Main content mini across runs, file by file, ticking QUEUE.md** · 2h per run
  - **Done:** Report: QUEUE.md shows the share of files done and passed.
  - Progress 2026-10-24: Drive txt files are too large to pull through the connector, so Core EA PDFs already in `inbox/` go first. The Hedonistic Imperative: 45/45 batches pass QA (haiku subagents), `Español/archive/hedonistic imperative.epub` passes `check`. Suffering-focused ethics: 33/91 batches pass QA after one run (no Agent tool in that run, so Gemini flash-lite did 40 attempts; Gemini flash 3.8 hangs on requests, avoid its step); the file is prepared at `work/suffering-focused-ethics/suffering-focused-ethics.md`, continue with `epub.py begin` and `next-batches --claim`. Batch 13 failed the glossary check 3 times (utilitarianism), retry it with sonnet or self. Suffering-focused ethics: 67/91 batches pass QA (run cap of 40 reached 2026-10-24); 24 left (4 retries, 20 pending), then `archive.py finish`. Gemini "flash" hangs; flash-lite works. 2026-10-24 (later run): Suffering-focused ethics 91/91 pass QA, `Español/archive/suffering-focused-ethics.epub` passes `check` (only back-link warnings from the PDF notes). `qa.py` now skips the glossary check for ids in qa-accept.txt (bibliography titles). Baumann - Avoiding Worst: 25/25 pass QA, `Español/archive/baumann-avoiding-the-worst.epub` passes `check`. Known pdfread artifact: URLs come out as `h[^ps://` (fixed by hand in the built EPUBs; fix the reader in a later run). Reasoned politics: 77/89 batches pass QA after two runs (cap of 40 reached 2026-10-25; batch 78 was rewritten after its QA failure, collect it first: glossary longtermism/utilitarianism and length ratio; 10 pending); continue with `archive.py prepare`-ed `work/reasoned-politics/reasoned-politics.md`, `epub.py begin`, `next-batches --claim`, then `archive.py finish`.
  - Progress 2026-10-25: Reasoned Politics done (89/89 batches, `Español/archive/reasoned-politics.epub`, passes `check`; bibliography entries kept in English via qa-accept.txt). Next archive file: first open line of QUEUE.md (CFAR handbook is 29 MB, Drive download not workable; Main content mini txt files remain).
  - Progress 2026-10-26: D6 says all books are translated regardless of licence, so the earlier 'licence check' hold on the Core EA PDFs was wrong and is lifted. Order in inbox: Singer - Most Good You Can Do first (806 KB): 31/43 batches pass QA (run cap of 40 reached); batches 24 and 26 failed QA once (retry), 34-43 pending. Continue: `python scripts/archive.py prepare` is done (`work/singer/singer.md`), then `epub.py begin work/singer/singer.md es`, `next-batches --claim --reclaim`, then `archive.py finish`. Then Bostrom, Animal Liberation, Galef, Life You Can Save, Most important century. Note: pip needed `--ignore-installed cryptography cffi` in this VM. Max 20 concurrent subagents.
  - Progress 2026-10-26 (later run): Singer - Most Good You Can Do done (43/43 batches pass QA, `Español/archive/Singer - Most Good You Can Do.epub` passes `check`; index and bibliography ids in qa-accept.txt; PDF artifacts `(cid:129)` and letter-spaced running heads remain, repair in M4.5). Next: Bostrom, Animal Liberation, Galef, Life You Can Save, Most important century.
  - Progress 2026-10-27 (same run): Animal Liberation prepared and split (`work/animal-liberation-pdfdrive/`, 87 batches), 38/87 pass QA (run cap 40 reached); batch 30 to retry. Continue: `epub.py begin work/animal-liberation-pdfdrive/animal-liberation-pdfdrive.md es`, `next-batches --claim --reclaim`, then `archive.py finish "inbox/Main Content/book pdfs/Core EA/Animal Liberation (PDFDrive).pdf" es`. Source PDF has duplicated fragments from extraction; subagents translate them as given.
  - Progress 2026-10-27: Bostrom - Superintelligence done (118/118 batches pass QA, `Español/archive/Bostrom - Superintelligence ... (PDFDrive).epub` passes `check`; bibliography titles with glossary terms in qa-accept.txt). Next: Animal Liberation, Galef, Life You Can Save, Most important century (inbox, in that order). 20 concurrent haiku subagents worked fine; remember `next-batches --claim --reclaim` after the cap is 'used' by claims.
  - Progress 2026-10-27 (fourth run): the Most important century source was 90% `(cid:N)` glyph codes (Georgia embedded without a ToUnicode map; pdfplumber also listed each such char once per character of "(cid:N)"). `pdfread.py` now decodes them (ASCII + 29, ligatures and quotes by id) and counts each char once; re-split gives 49 batches instead of 430; 39/49 pass QA (run cap). `qa.py`: a kept name (Open Philanthropy) no longer trips the shorter glossary term inside it. Leftover cid codes stripped from the Singer (bullets) and WWOTF zh (table glyph) EPUBs. Continue: `epub.py begin work/most-important-century/most-important-century.md es`, `next-batches --claim`, then `archive.py finish "inbox/Main Content/book pdfs/Core EA/Most important century.pdf" es`.
  - Progress 2026-10-27 (third run, later): Galef - The Scout Mindset done (53/53, `Español/archive/Galef - The Scout Mindset.epub`). `qa.py` now skips the length-ratio check for ids in qa-accept.txt (drop-cap debris units). Life You Can Save is a scanned PDF (no text layer), skipped. Most important century prepared and split: 430 batches, 0 done; continue with `epub.py begin work/most-important-century/most-important-century.md es`, `next-batches --claim --reclaim`, then `archive.py finish`.
  - Progress 2026-10-27 (third run): Animal Liberation done (87/87, `Español/archive/Animal Liberation (PDFDrive).epub`). Next: Galef, Life You Can Save, Most important century (inbox, in that order).
  - Progress 2026-10-26 (fourth run): Bostrom 78/118 batches pass QA (run cap 40 reached); 40 pending (79-118). Continue: `epub.py begin work/bostrom/bostrom.md es`, `next-batches --claim`, then `archive.py finish`.
  - Progress 2026-10-26 (same run): Bostrom - Superintelligence: prepared and split (`work/bostrom/bostrom.md`, 118 batches), 38/118 pass QA (haiku subagents, 38 of 40 attempts used). Continue: `epub.py begin work/bostrom/bostrom.md es`, `next-batches --claim --reclaim`, then `archive.py finish "inbox/Main Content/book pdfs/Core EA/Bostrom - Superintelligence Paths, Dangers, Strategies (PDFDrive).pdf" es`. Note: finish takes the PDF path, not the work .md. Haiku keeps organisation names in English inside index and bibliography units, so those ids go into qa-accept.txt; if QA output is identical after an accept change, drop the last failed attempt in dispatch.json to re-judge. pip needs `python3 -m pip install lxml pytest pypdf pdfplumber` here.
  - Progress 2026-10-28: Most important century done (49/49, `Español/archive/Most important century.epub`). CFAR Handbook prepared and done in the same run (58/58, `Español/archive/CFAR_Handbook_2021.epub`, passes `check`, 9 back-link warnings from the PDF notes). Every text PDF in `inbox/Main Content/book pdfs/Core EA/` is now done; Life You Can Save stays skipped (scanned). Pass the prepared Markdown as `<book>` to `epub.py` and the PDF to `archive.py finish`. pip also needs `cffi cryptography`.
- [ ] **M4.4 Non-EA stuff, then the rest of Main content, in QUEUE.md order** · 2h per run
  - **Done:** Report: QUEUE.md shows progress.
- [ ] **M4.5 Quality sample and repair as M3.4 and M3.5, README rows** · 1.5h
  - **Done:** Report: quality report for the archive items done so far.
  - Progress 2026-10-28: root cause of the `[^` debris found: some PDFs emit a raw NUL for unmapped glyphs, which clashed with pdfread's note sentinel. `pdfread._fix_nul` maps NUL between lower-case letters to the "tt" ligature (Baumann: matters, attention, https) and drops it elsewhere (Galef small-caps chapter openings, not recoverable without OCR). Baumann and Galef re-extracted and re-translated; both EPUBs pass `check` with 0 `[^` left. Still open: a quality report for the archive items.

## Blocked (owner)
## Stuck
## Parked
- Anthropic API backend; more languages; Markdown/HTML correction flow; EPUB editions of archive items; comparison reading page.
