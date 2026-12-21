# EA books translation: autodev status
Demo: none ([D5]; output is EPUBs and reports in this folder) · Repo: Pato-desu/Translated-Effective-Altruist-books (public) · Branch: main · Runs: see ../AutoAutoDev/PORTFOLIO.md
Status (2026-12-21): M4.3/M4.4 archive texts to Spanish: QUEUE.md 2,612 done, 503 open, 356 skipped; 1 file in flight (`gpi / Tarsney-Epistemic-Challenge-to-Longtermism.txt`, version 4 of 2022, work/gpi-tarsney-epistemic-challenge-to-longtermism: 10/18 batches pass after one Gemini run; left: batch 14 raw '<' where the source has `&lt;`, batches 17-18 references (accept), batch 2 letter-spaced lines misaligned (redo in chunks), batch 5 unit c000u0510 'mill%%%n' passed QA but is garbled). This slice finished 2 files with the free Gemini route (GPI research agenda 2019; Trammell & Korinek, economic growth under transformative AI, batch 1 re-aligned by hand after Gemini shifted lines around a footnote), ticked the evidentialists-wager copy as a duplicate and skipped a letter-spaced export of the same paper. QA now rejects leaked HTML entities and words in another script (Gemini put `&eacute;` and Arabic/Japanese/Chinese words into Spanish text); the earlier leaks were fixed in 7 Spanish posts and `Español/suffering-focused-ethics.epub` (138 literal entities), list in `reports/entity-leaks.md`. 162 tests pass.
## Look at this (2 min)
- `Español/Hacer el bien mejor...epub`: the missing end of Notes and the Index are now in Spanish (65 passages; 8 bare reference titles stay in English by design). `reports/audit-doing-good-better-es.md` shows 0.2% English.
- `Español/Racionalidad...epub`: 790 lost external links were put back; 97.8% of the original links are present (`reports/audit-rationality-es.md`). About two thirds of them sit on position-matched words, not the exact anchor words.
- `reports/consistency-*.md`: term drift per chapter. Doing Good Better mixes "altruismo eficaz" and "altruismo efectivo" (30 of 49 units use "efectivo"); Rationality uses "IA amistosa".
## Waiting for you
D1 (Spanish variant), D2 (how Claude translates), D6 (licences), D13 (Simplified Chinese, who checks Chinese quality), D15 (one EPUB per book, PDF as a bonus): defaults applied, review at the next gate.
## Owner to-do
- None for the archive: the Drive API key is in the cloud environment (2026-10-28, [D18]; checked working 2026-12-19); runs fetch every file themselves.
- Optional: a text copy or OCR of `Singer - Life You Can Save.pdf` (scanned, no text layer) into `inbox/` (~5 min).
## Owner checks (optional)
## Decisions taken (for review)
D3, D4, D5, D7, D8, D9, D10, D11 (owner: push to main), D12, D14: see DECISIONS.md.
## Blocked
## Milestone reviews
### M0 Foundation (2026-10-21)
- Built: EPUB core (read, byte-exact repack, structural `check`), segmenter (XHTML, standalone HTML, Markdown, plain text, plus NCX labels and OPF title/description) with numbered placeholders, batch builder (8,000 weight, CJK counts 3x), merger, QA gate for es and zh, CLI.
- Evidence: identity merge of all four existing EPUBs gives a tree identical to the original (canonical XML equal, so every link, id, image and text is unchanged); re-splitting gives byte-identical batches; seeded bad outputs (dropped or extra placeholder, extra or missing id, English left, absurd length, wrong glossary term, half-width Chinese punctuation, stray English phrase) are all rejected for es and zh. Doing Good Better = 1,970 units / 68 batches; Rationality = about 11,450 units / roughly 380 batches (about 3.06M characters), so the 40-batch cap means many runs.
- Pillars: faithful and complete (every text run becomes a unit; merge refuses missing or failed units), structure survives (placeholders; protected blocks such as `pre` and `code` are never sent), cloud only (stdlib + lxml), resumable (committed batches, merge re-validates), cheap by default (batch cap and QA belong to M1.4). Limits found: a list item that holds a nested list is split in two units around it; `alt` and `title` attributes are not translated yet; very long single paragraphs get a batch of their own; the original Rationality EPUB uses HTML entities, so `check` needs `--lenient` for it (the Spanish one is strict-clean).
- Not done (by design, other tasks): audit (M1.2), glossary files (M2.2, M3.3), status/next-batches and the batch cap (M1.4).
### M1 Prove the routes (2026-10-21)
- Routes: subagents with `model: haiku` work in the coordinator session (M1.3 pilot, 3 of 3 passed QA) but the studio subagent that ran this build had no Agent tool, so it used the `self` route for 2 small batches (route ladder step 4, works). Gemini backup works for es (4 of 5 pilot batches) and poorly for zh (2 of 5). Drive: lists folders fine, but file download of a 7 MB PDF fails (connection closed), so PDFs need `inbox/` drops. Publishing script ready, run by the coordinator.
- Pillars: faithful and complete holds (QA gate and merge refuse missing units; the patch path only changes units that were still English); cloud only holds (pypdf, pdfplumber, reportlab, lxml, pytest); cheap by default holds but is untested at scale because the cap is 40 batches per run and there is no subagent in the studio run; resumable holds (batches, dispatch.json, patch folders are committed).
### M2 tooling (2026-10-21)
- Built and tested: `scripts/pdfread.py` (outline chapters, headers/footers/page numbers dropped, hyphens joined, superscript digits to `[^cK-N]` markers, notes section to definitions), `scripts/mdepub.py` (single-file EPUB with nested contents, notes with back links, zh-Hans tag, CJK CSS), Chinese glossary of about 100 terms with a format test. Not verified on the real books because the PDFs are missing; the first run on the real Precipice may need heuristics tuned (paragraph breaks come from first-line indent, note numbering restarts per chapter).
### M3 Spanish repair so far (2026-10-21)
- M3.1 patch of Doing Good Better, M3.2 link restoration (Rationality 30% to 97.8%), M3.3 glossary and consistency reports, M3.6 README in both languages. Left: M3.4 sample review and M3.5 re-translation (need subagents), M3.7, M3.8. Rationality still has 193 passages in English, almost all bibliography entries and English chapter headings, left as they are.
### M3 review (2026-10-23)
- Complete: Doing Good Better (gaps patched, 0.2% English), Rationality (links 98.8% kept, 13 merged-dialogue chapter files redone from the source structure via `patch.py refile-split/refile-apply`; audit 0.6% English, the rest bibliography and titles by design), both Chinese books. 120 tests pass; all four EPUBs pass `check`.
- Partial: the redone chapter files still reference a stylesheet (`../Styles/SEQUENCES.css`) that the original EPUB also lacks (harmless warning). Style items (tu/usted, quote style) stay as D1 A allows. Only ~3% of Rationality batches were read by a reviewer.
- Pillars hold: faithful (QA gate on every redo), one EPUB per book, cloud only, resumable (work/ committed).
- Cost: M3.5b was 15 Haiku batches in one slice.
- Next: M4 (Drive archive to Spanish) starts with M4.1.

## Feedback log
- 2026-11-10 (owner): "why are the 2 original (English) books separated from all the others? Put them with the other books. Posts should be in their own folder, separate from books." New layout [D21]: books at the top of each language folder, shorter texts in `posts/`; task M4.8, done before the next translation wave.
- 2026-10-30 (owner, in session): "the readme looks all wrong, with a million things that are not books; the non books should not be listed there." README tables now hold only the 14 books; 826 shorter texts moved to ARCHIVE.md / ARCHIVE.es.md / ARCHIVE.zh.md, linked from the README ([D20]); new text rows go straight to the archive pages.
- 2026-10-28 (owner session): opening the Drive folders was not enough (the connector lists only files the owner opened, and caps downloads at ~10 MB). The owner added `GOOGLE_DRIVE_API_KEY` to the cloud environment: `scripts/drive.py` reads the archive directly ([D18], M4.6). Owner also asked that English originals be published like the translations: 14 originals moved from `inbox/` to `English, Original/archive/`, README tables got an Original column, `inbox/` is now a git-ignored download cache. Gate ended; next run does M4.7 (first live call, map the archive into QUEUE.md) and then M4.3/M4.4.
- 2026-10-22: owner said "D13 go" in session: Chinese translations of Precipice and WWOTF go ahead and publish. Precipice split into 76 batches (work/precipice/zh, source work/precipice/precipice.md from pdfread); Gemini route 26/76 passed QA after the 40-attempt run cap. Next run: `epub.py begin` then `translate_gemini.py run work/precipice/precipice.md zh --limit 40`, then mdepub, then WWOTF.
- 2026-10-22 (afternoon): Precipice zh 63/76 batches passed QA via haiku subagents; run cap (40) reached. Next run: `epub.py begin`, retry batches 62, 68, 70, 74 (glossary and punctuation errors), then 9 pending, then mdepub.
- 2026-10-22 (evening): Precipice zh 76/76 passed QA, EPUB built.
- 2026-10-22: D1 A and D2 A locked; D15 EPUB only, M2.6 dropped.
feedback-sha:
Last notified:
## Next run
Precipice zh finished and built (Chinese/危崖 The Precipice.epub). The Precipice PDF text came from work/precipice/precipice.md. Next: What We Owe the Future needs the owner's PDF in inbox/ (see Owner to-do); until then M3.5b, M3.7. Older notes:
Precipice PDF read and checked (M2.3 progress in TASKS.md). Next: `python scripts/pdfread.py` to work/, `epub.py split ... zh`, `begin`, then batches (cap 40, self route cap 15 without Agent). The 2026-10-22 slice had no Agent tool and did not start the full-book translation.
If the PDFs are in `inbox/`: `python scripts/pdfread.py inbox/<pdf>`, check chapters and notes against the book's contents, `epub.py split` the Markdown for zh, then M2.3 in batches of 40 per run. Otherwise M3.4 and M3.5 with subagents. Earlier plan: M0.1 to M0.5: scaffold, EPUB core, segmenter, merger and QA gate. Then M1.1 to M1.5 test the Drive and PDF route, subagent model and effort, Gemini and the push to the public repo from the cloud; then M2 translates the two Chinese books.
- 2026-10-23 (run 2): WWOTF zh 70/70 batches passed QA, EPUB built (Chinese/未来的亏欠 What We Owe the Future.epub). Next: M2.5 Sonnet review of a 3% sample of both Chinese books, README rows, then M3.5.
- 2026-10-23: WWOTF zh 45/70 batches passed QA (subagents; run cap 40 reached). Next run: `epub.py begin work/wwotf/wwotf.md zh`, retries first, then pending, then mdepub.

## M2 Chinese first (reviewed 2026-10-23)
- Complete: *The Precipice* (76 batches) and *What We Owe the Future* (70 batches) are translated to Simplified Chinese, each one EPUB in `Chinese/`, both pass `check`; the READMEs list them; sampled quality reviews in `reports/quality-*-zh.md` (verdict good, 2 batches repaired).
- Pillars: faithful translation (sampled), one file per book, EPUB only, no key needed (Claude route). Honest limits: both come from PDF text, so some notes lost their definition or marker (Precipice 672 notes/665 markers, WWOTF 798/829) and a few bare formula or citation fragments stay in English; only about 5% of batches were read by a person-like reviewer, the rest passed the automatic gate only.
- Cost: about 150 Haiku/Sonnet subagent batches over three runs, no Gemini needed for WWOTF; the run cap (40 attempts) means one book per run is realistic.
- Fixed on the way: `epub.py merge` now honours `qa-accept.txt`; dispatcher state of batches fixed by hand needs a `collect` run.
