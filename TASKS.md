# EA books translation: Tasks
> From SPEC.md v1. Tasks take 2 h or less. Each milestone ends with a Checkpoint the owner can check in the repo (EPUBs and reports; no demo page, [D5]).
> Done kinds: Test (automated) · Report (a generated report I read) · Owner (optional, never blocks).
> ⚠️Dn = depends on an open decision (DECISIONS.md).

| Milestone | Tasks | Hours |
|---|---|---|
| M0 Foundation | 5 | 8 |
| M1 Prove the cloud routes and finish Doing Good Better | 7 | 12 |
| M2 Quality, links, README and publishing | 7 | 11 |
| M3 Drive archive: Main content mini (release 2 proposal) | 5 | 8 |

## M0 — Foundation
- [ ] **M0.1 Scaffold (scripts/, requirements, pytest, config.py, .gitignore) and CLI skeleton** · 1h
  - **Done:** Test: `python -m pytest` passes on a trivial test; `python scripts/epub.py --help` lists commands.
- [ ] **M0.2 EPUB core: unpack, spine, repack, structural `check`** · 2h
  - **Done:** Test: round trip of the four EPUBs keeps all files, XML parses, manifest hrefs resolve, mimetype first and stored.
- [ ] **M0.3 Segmenter: XHTML to units with inline placeholders; batch builder (8,000 chars)** ⚠️D8 · 2h
  - **Done:** Test: nested inline tags, footnote links, images and entities survive; re-splitting an unchanged book gives identical batches.
- [ ] **M0.4 Merger: apply translated units back, write the EPUB** · 1.5h
  - **Done:** Test: identity translation reproduces the original text content and every link and id on both Rationality and Doing Good Better.
- [ ] **M0.5 QA gate (ids, placeholders, length ratio, untranslated English, glossary)** · 1.5h
  - **Done:** Test: seeded bad outputs (dropped placeholder, extra id, English left, huge length ratio) are all rejected; good output passes.
**Checkpoint M0:** the pipeline can split and rebuild the existing books without changing them.

## M1 — Prove the cloud routes and finish Doing Good Better
- [ ] **M1.1 Map the Drive archive: walk Main content mini with the read-only Drive connector, fetch one plain-text and one HTML file, write `sources.md`** ⚠️D9 · 1.5h
  - **Done:** Report: `sources.md` lists every file of the mini folder (path, Drive id, format, size, licence note) in translation order, and notes the tops of the Non-EA and Main content folders; one file of each format was fetched. If the connector fails in the cloud, an owner item asks for `inbox/` drops (never blocks other tasks).
- [ ] **M1.2 Audit tool and first audit reports for both books** · 2h
  - **Done:** Report: `reports/audit-*.md` flags the Doing Good Better gaps (end of Notes, Index) and lists lost external links and untranslated spans in Rationality; I read them.
- [ ] **M1.3 Translation brief TRANSLATE.md, glossary seed, and a 5-batch pilot with Haiku at low effort, then the same with Sonnet** ⚠️D1 ⚠️D2 · 2.5h
  - **Done:** Report: CLAUDE.md "Environment notes" says whether the routine can start subagents and honours model and effort; pilot QA results and a side-by-side judgement of Haiku vs Sonnet (or of the run's own model, if no subagents) are in `reports/pilot.md`; cost per 1,000 words recorded.
- [ ] **M1.3b Gemini backup: `scripts/translate_gemini.py` reading `GEMINI_API_KEY_TRANSLATIONS`, list models, pick the cheapest Flash-Lite, 5-batch pilot** ⚠️D2 · 1.5h
  - **Done:** Test: with a fake HTTP layer the script retries on 429/5xx and never prints the key; Report: a real 5-batch pilot passes QA and `reports/pilot.md` compares it with the Claude pilot. If the variable is empty in the run, note it in INBOX.
- [ ] **M1.4 Dispatcher doc and resume logic (`status`, `next-batches`, batch cap, retry then escalate)** · 1.5h
  - **Done:** Test: with a fake translator, killing it midway and restarting translates each batch exactly once.
- [ ] **M1.5 Translate Doing Good Better's missing parts and rebuild the EPUB** ⚠️D4 · 2h
  - **Done:** Report: the audit shows no untranslated English apart from proper nouns, URLs and the index; the EPUB passes `check`.
- [ ] **M1.6 M1 review (self-review against the pillars)** · 0.5h
  - **Done:** Report: AUTODEV.md notes how each pillar holds.
**Checkpoint M1:** Doing Good Better is complete; the owner knows from M1.1 and M1.3 what the cloud can and cannot do.

## M2 — Quality, links and README
- [ ] **M2.1 Restore lost external links by text position** · 2h
  - **Done:** Test: on fixtures and on both books, at least 95% of original external links are present; audit confirms.
- [ ] **M2.2 Glossary from the existing translations and a consistency report** · 2h
  - **Done:** Report: `glossary.es.tsv` has the fixed terms; `reports/consistency-*.md` lists term drift per chapter.
- [ ] **M2.3 Sonnet review of a 3% sample per book, `reports/quality-*.md`** · 2h
  - **Done:** Report: sampled batches, issues found, and a ranked list of the worst batches.
- [ ] **M2.4 Re-translate the worst batches within the per-run cap, merge, rebuild** · 2h
  - **Done:** Report: before and after QA scores for the batches redone; EPUBs pass `check`.
- [ ] **M2.5 README and README.es: new methodology, commands, licences, how to add a book, honest quality notes** ⚠️D6 ⚠️D10 · 1h
  - **Done:** Test: every command in the README runs; both languages say the same.
- [ ] **M2.5b Publish to the public repo: mirror script and `claude/publish` branch, public file list** ⚠️D11 · 1.5h
  - **Done:** Report: if the routine can reach Pato-desu/Translated-Effective-Altruist-books, the branch is pushed with exactly the public files; otherwise INBOX asks for the access step (3 min) and the mirror script is tested against a local bare repo.
- [ ] **M2.6 Release candidate: final audits, M2 review** · 1h
  - **Done:** Report: AUTODEV.md lists what is complete, what is partial and what costs how much.
**Checkpoint M2 (release candidate):** both books audited, links restored, worst batches redone, README current.

## M3 — Drive archive: Main content mini (release 2, proposal)
- [ ] **M3.1 Confirm the translation order inside the mini folder and the licence notes in `sources.md`; show it in INBOX** ⚠️D6 ⚠️D9 · 1h
  - **Done:** Report: INBOX lists the first 10 files so the owner can veto.
- [ ] **M3.2 Plain-text and HTML path: segment, batch, merge in place under `Español/archive/`** ⚠️D12 · 2.5h
  - **Done:** Test: one plain-text and one HTML file from the mini folder translate with a fake translator and rebuild with identical structure.
- [ ] **M3.3 Translate the mini folder across runs, file by file** · 2h per run
  - **Done:** Report: `status` shows the share of files whose batches all passed QA.
- [ ] **M3.4 Quality sample and repair as M2.3 and M2.4** · 1.5h
  - **Done:** Report: quality report for the new book.
- [ ] **M3.5 README table rows, publish to the public repo, release candidate** · 1h
  - **Done:** Test: README table matches reality.

## Blocked (owner)
## Stuck
## Parked
- Direct Anthropic API backend (batch API); more languages; Markdown/HTML correction flow; comparison reading page.
