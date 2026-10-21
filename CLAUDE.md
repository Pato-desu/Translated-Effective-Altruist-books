# EA books translation
EPUB translations of Effective Altruism and Rationality books, made by Claude in the cloud with no Calibre. Adopted into AutoAutoDev on 2026-10-21 from Pato-desu/Translated-Effective-Altruist-books (history kept). The owner reviews the translated EPUBs and reports, not code.
## Source of truth
- SPEC.md (what), DECISIONS.md (choices), TASKS.md (plan, tasks of 2 h or less closed by their Done check), AUTODEV.md (status), README.md and README.es.md (public, keep current). Owner input arrives via the root FEEDBACK.md and the idea's file under ../../ideas/apps/ (brief copy in brief/).
- Tie-breaker: a faithful translation that reads naturally in the target language and opens cleanly in any e-reader. An explicit SPEC.md decision wins.
- Routine runs follow `/.autoautodev/PROTOCOL.md` (repo root).
## Layout
- `English, Original/` source EPUBs, `Español/` translated EPUBs (one folder per target language, named by the language). Never edit a source EPUB.
- `scripts/` the pipeline (Python 3, `requirements.txt`). `work/<book>/<lang>/` batches, translated batches and QA results, committed so a run can resume and so they act as translation memory. `reports/` generated audit and quality reports. `glossary.<lang>.tsv` fixed term pairs. `inbox/` source files (EPUBs, PDFs) fetched or dropped in for new books. `QUEUE.md` the tracked translation list. Output folders: `Español/` and `Chinese/`.
- `TRANSLATE.md` is the brief every translating subagent receives.
## Tech
- Python 3.11, stdlib plus lxml and pytest. No Calibre, no GUI. The Claude route needs no key; the Gemini backup uses the environment variable `GEMINI_API_KEY_TRANSLATIONS` ([D2]), never printed, logged, committed or passed on a command line.
- Commands (run in this folder): `python -m pytest` · `python scripts/epub.py audit <book> <lang>` · `python scripts/epub.py split <book> <lang>` · `python scripts/epub.py merge <book> <lang>`. Update when they change.
- Translating: the run hands batch files to subagents with `model: haiku` and low effort ([D2]); each writes its `.out.json`; `scripts/epub.py qa` checks it before merge. Never put translated text into the repo that skipped QA.
- Network: the Claude route needs none; Gemini calls go to generativelanguage.googleapis.com. New material comes only from the existing folders, `inbox/`, or the EA Archive Google Drive (root `1CSKOlo2nE9JtD1u8fUssMyTqOoJEeYMQ`) through the routine's read-only Drive connector, in the owner's folder order: Main content mini, Non-EA, Main content ([D9]); never the whole archive zip. Record each file in `sources.md`. No other web scraping. Plain text and HTML stay in their format ([D12]); PDFs are read as text into Markdown chapters in `work/`, scanned ones are skipped; the published result is one EPUB per book ([D12], [D15]).
- Queue: `QUEUE.md` is the tracked list of what to translate; take its first open line ([D14]). Priority 0 is the two Chinese-first PDFs ([D13]); outputs go to `Chinese/` and `Español/`, one file per book (EPUB; a PDF edition is a bonus, [D15]).
- Publishing ([D11]): the owner authorized it in the routine prompt. After pushing the private repo at the end of a run, copy the public files (EPUBs, `Chinese/`, `Español/`, README.md, README.es.md, `reports/`, `glossary.*.tsv`, `QUEUE.md`; never `work/`, `inbox/`, keys or anything else) into the second attached repository Pato-desu/Translated-Effective-Altruist-books (find its clone with `git remote -v` in the sibling folders), commit normally and push to its `main`. Never force-push; skip if nothing changed. Use `scripts/publish.py` once M1.5 exists.
## Definition of done
- pytest passes; every EPUB in `Español/` unzips, parses and passes `scripts/epub.py check`; the audit report is current; the README table matches reality.
## Environment notes
- Cloud runs: Linux VM, Trusted network (PyPI reachable for lxml and pytest). The routine's allowed tools lacked a subagent tool until 2026-10-21, when `Agent` was added; M1.3 verifies subagents work and honour model and effort, and records the result here.
## Owner
- Writes in English and Spanish. Commits end with: Co-Authored-By: Claude <noreply@anthropic.com>
