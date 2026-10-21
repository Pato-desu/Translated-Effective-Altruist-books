# EA books translation: autodev status
Demo: none ([D5]; output is EPUBs and reports in this folder) · Branch: claude/autoautodev · Runs: see ../../PORTFOLIO.md
Status: M0 Foundation done 2026-10-21 (M0.1 to M0.5, 64 tests green): the pipeline can split the existing books into 8,000-character batches, rebuild them unchanged, and QA translated batches for Spanish and Chinese. Nothing is translated yet. First translation job stays The Precipice and What We Owe the Future into Chinese (M1 proves the routes first, then M2).
## Look at this (2 min)
Nothing new to try yet. The two existing Spanish EPUBs are in `Español/` (your newer local copies of 2026-04-29 replaced the committed ones).
## Waiting for you
D1 (Spanish variant), D2 (how Claude translates), D6 (licences), D13 (Simplified Chinese, who checks Chinese quality), D15 (one EPUB per book, PDF as a bonus): defaults applied, review at the next gate.
## Owner to-do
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
## Feedback log
feedback-sha:
Last notified:
## Next run
M0.1 to M0.5: scaffold, EPUB core, segmenter, merger and QA gate. Then M1.1 to M1.5 test the Drive and PDF route, subagent model and effort, Gemini and the push to the public repo from the cloud; then M2 translates the two Chinese books.
