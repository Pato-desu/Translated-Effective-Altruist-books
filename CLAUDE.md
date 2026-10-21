# EA books translation
EPUB translations of Effective Altruism and Rationality books, made by Claude in the cloud with no Calibre. Adopted into AutoAutoDev on 2026-10-21 from Pato-desu/Translated-Effective-Altruist-books (history kept). The owner reviews the translated EPUBs and reports, not code.
## Source of truth
- SPEC.md (what), DECISIONS.md (choices), TASKS.md (plan, tasks of 2 h or less closed by their Done check), AUTODEV.md (status), README.md and README.es.md (public, keep current). Owner input arrives via the root FEEDBACK.md and the idea's file under ../../ideas/apps/ (brief copy in brief/).
- Tie-breaker: a faithful translation that reads naturally in the target language and opens cleanly in any e-reader. An explicit SPEC.md decision wins.
- Routine runs follow `/.autoautodev/PROTOCOL.md` (repo root).
## Layout
- `English, Original/` source EPUBs, `Español/` translated EPUBs (one folder per target language, named by the language). Never edit a source EPUB.
- `scripts/` the pipeline (Python 3, `requirements.txt`). `work/<book>/<lang>/` batches, translated batches and QA results, committed so a run can resume and so they act as translation memory. `reports/` generated audit and quality reports. `glossary.<lang>.tsv` fixed term pairs. `inbox/` source EPUBs the owner drops in for new books.
- `TRANSLATE.md` is the brief every translating subagent receives.
## Tech
- Python 3.11, stdlib plus lxml and pytest. No Calibre, no GUI, no API key needed.
- Commands (run in this folder): `python -m pytest` · `python scripts/epub.py audit <book> <lang>` · `python scripts/epub.py split <book> <lang>` · `python scripts/epub.py merge <book> <lang>`. Update when they change.
- Translating: the run hands batch files to subagents with `model: haiku` and low effort ([D2]); each writes its `.out.json`; `scripts/epub.py qa` checks it before merge. Never put translated text into the repo that skipped QA.
- Network: translating needs none. New books come only from the existing folders, `inbox/`, or the EA Archive Google Drive linked in the README, one named file at a time, through the routine's read-only Drive connector or a public download if the network allows ([D9]); never the whole archive. Record each in `sources.md`. No other web scraping.
## Definition of done
- pytest passes; every EPUB in `Español/` unzips, parses and passes `scripts/epub.py check`; the audit report is current; the README table matches reality.
## Environment notes
- Cloud runs: Linux VM, Trusted network (PyPI reachable for lxml and pytest). Whether subagents accept a model and effort setting inside the routine is verified by task M1.3; record the result here.
## Owner
- Writes in English and Spanish. Commits end with: Co-Authored-By: Claude <noreply@anthropic.com>
