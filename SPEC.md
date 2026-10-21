# EA books translation: Spec
> v1 2026-10-21, written by Claude from the owner's brief and the existing repo. "(proposal)" = designed by Claude, open to change. [Dn] = DECISIONS.md.
> Tie-breaker: a faithful translation that reads naturally in the target language and opens cleanly in any e-reader. An explicit decision in this spec wins.
## 0. Original brief (verbatim)
Full text in [brief/[P1] EA books translation.txt](brief/%5BP1%5D%20EA%20books%20translation.txt); the repo's own READMEs are in brief/ too:
> adopt a repo that until now had translations made with AI and Calibre. I wonder if I can make it to be full API no calibre needed so it could work in the cloud. if not, i can see myself giving it access to Calibre and my computer use
> Yes, and let's use Claude for now, if it could choose the model it should be a small one without effort
> could it get the books from the google drive referenced in the readme? the readme should be updated with the new methodology
## 1. Pitch and pillars
A Calibre-free pipeline that takes an English book (EPUB, or HTML/PDF turned into EPUB), translates it with Claude in batches, checks the result and writes a valid translated EPUB, all inside a cloud routine run. It starts by auditing and finishing the two existing Spanish books (Rationality: From AI to Zombies, Doing Good Better), then improves their quality, then takes new books from the EA Archive's Google Drive or from files the owner drops in.
Pillars:
1. Faithful and complete: nothing silently dropped, summarised or left in English; every gap is reported. (Rules out: skipping hard passages.)
2. The book structure survives: footnotes, internal links, external links, images, headings, table of contents and metadata. (Rules out: plain-text round trips.)
3. Cloud only: no Calibre, no GUI, no computer use, no API key required. (Rules out: tools that need the owner's PC.)
4. Cheap by default: the smallest model at low effort first, a bigger model only where QA says the small one failed, and a cap on batches per run. (Rules out: re-translating everything with the best model.)
5. Resumable: a run can stop anywhere and the next one continues from the committed batches. (Rules out: one-shot scripts.)
## 2. Audience, device, input, language
Spanish-speaking readers of EA and rationality books, on any e-reader. The owner reviews EPUBs and short reports. Source language English; target Spanish first, any language later ([D1]).
## 3. Main jobs
1. Audit a translation: per chapter, how much is still English, which links and footnotes are missing.
2. Translate or repair: split a book into batches, translate them, QA them, merge them, write the EPUB.
3. Improve quality: glossary, consistency, a sampled review by a stronger model, targeted re-translation of the worst batches.
4. Add a new book: fetch one file from the EA Archive (or take it from `inbox/`), convert to EPUB if needed, translate.
## 4. Release 1 features and acceptance
F1 EPUB core: unpack, list the spine, repack to a valid EPUB (mimetype first and stored, container and OPF intact). Accept: round trip of all four existing EPUBs keeps every file and every XML parses; manifest hrefs resolve.
F2 Segmenter and merger: turn each XHTML file into translatable units (paragraphs, headings, list items, table cells, footnote bodies) with inline tags replaced by numbered placeholders; merge puts the translation back with the original tags and attributes. Accept: identity "translation" gives a byte-equivalent text content; links, ids and images are unchanged.
F3 Batches: groups of units up to a character budget (default 8,000, as the owner used), each a small JSON file with stable ids, committed under `work/`. Accept: split then merge is lossless; re-splitting an unchanged book gives the same batches.
F4 QA gate: per translated batch check ids match, placeholders match, length ratio is plausible, no large untranslated English, glossary terms respected. Accept: seeded bad outputs (dropped placeholder, English left, missing id) are all caught.
F5 Audit: compare original and translated EPUBs and write `reports/audit-<book>-<lang>.md`: per file, share of units still in English, missing external links, missing footnote targets, empty files. Accept: it flags the known gaps in Doing Good Better (end of Notes, Index).
F6 Translation brief: TRANSLATE.md, the prompt every subagent gets: register, placeholder rules, what never to translate (code, URLs, names in references), glossary use. Accept: pilot output on 5 batches passes QA.
F7 Model and effort control: the run dispatches translation subagents with `model: haiku` and low effort, retries QA failures once with the same model, then escalates that batch to `sonnet` ([D2]). Accept: M1.3 records which settings the cloud routine honoured and the measured cost per 1,000 words.
F8 Finish Doing Good Better: translate what the audit lists as missing and rebuild the EPUB. Accept: audit shows no English left except proper nouns, URLs and the index entries [D4].
F9 Links: restore external links the old plugin lost, by matching link text positions between original and translation. Accept: audit shows at least 95% of original external links present in the Rationality and Doing Good Better translations.
F10 Quality pass: glossary built from the existing translations, a consistency report, and a Sonnet review of a random sample (about 3% of batches per book) with the worst batches re-translated. Accept: `reports/quality-<book>-<lang>.md` lists sampled batches, issues found and fixes made.
F11 README and README.es: methodology (no more Calibre), commands, table of books with model and status per chapter range, how to add a book. Accept: README text matches what the scripts do; both languages agree.
F12 Source fetch [D9]: get one named book at a time from the EA Archive Google Drive (the forum post linked in the README) with the routine's read-only Drive connector, or by public download if the cloud network allows it; never the 2 GB archive zip. Accept: M1.1 records which route works from the cloud and writes `sources.md` (book, Drive file id, format, licence note, local path under `inbox/`). If neither route works, an owner item asks for the file to be dropped in `inbox/`.
F13 Source import (proposal): the Archive holds mostly HTML and PDF, so a book that is not an EPUB is converted first (HTML via pandoc or a small script, PDF only when its text layer is clean) into an EPUB with chapters, then goes through the same pipeline. Accept: one HTML book from the Archive becomes a valid EPUB whose audit is clean. Not part of release 1's gate; planned for release 2.
## 5. Systems and starting numbers (scripts/config.py)
`batchChars: 8000` · `maxBatchesPerRun: 40` (a run stops translating there and leaves the rest) · `model: haiku`, `effort: low`, `escalateModel: sonnet` · `lengthRatio: 0.9-1.5` for English to Spanish · `sampleRate: 0.03` · `targetLang: es`.
## 6. Content
Spanish target: neutral Latin American Spanish, no voseo [D1]. Titles of the existing translations stay. Technical terms follow `glossary.es.tsv`. The EA Forum and LessWrong terms (for example "x-risk", "Bayesian") get fixed renderings, decided once.
## 7. UX
No UI. The owner opens the EPUBs from the repo and reads `reports/`. The routine shows progress in AUTODEV.md and the hub card (chapters done per book).
## 8. Look and sound
Not applicable. EPUBs keep the source books' own styling.
## 9. Saving
All state is files in the repo: `work/` (batches and outputs), `glossary.<lang>.tsv`, `sources.md`, `reports/`.
## 10. Tech
Python 3.11, stdlib + lxml + pytest. `scripts/epub.py` (CLI), `epubcore.py`, `segment.py`, `qa.py`, `audit.py`. Translating itself is done by the run's subagents reading and writing batch JSON, so no API key is needed [D2]. An optional direct-API backend (Anthropic API key in the routine's environment) is a Later item. No demo page [D5]; ships as EPUB files and reports in the repo.
## 11. Edge cases
Nested inline tags; footnote links across files; `epub:type` noteref and footnote; MathML or code blocks; images with alt text; split chapters; right-to-left or CJK (later languages); very long paragraphs over the batch budget; empty paragraphs; entities; fixed-layout EPUBs; DRM (refuse and report); front matter and copyright pages [D6]; index entries; Drive quota or permission errors on public files.
## 12. Risks
(1) Whether the cloud routine's subagents accept a model and effort setting; if not, the run translates itself at the routine's own model and cost per batch rises, so the batch cap matters (M1.3 checks this first). (2) Plan usage: translating a whole new book, roughly 1 to 2 million characters, is many runs of work on a Pro plan, hence the batch cap and resumability. (3) A small model may produce flat or inconsistent Spanish: mitigated by the glossary, QA gate, sampled Sonnet review and escalation. (4) EPUB quirks break readers: mitigated by structural checks; no reader app exists in the cloud. (5) The Drive folder may not be reachable from the cloud (network allow-list, connector scope) or may have no EPUBs for the wanted book; the Archive states no licence [D6].
## 13. Later and out of scope
Later: more languages; direct Anthropic API backend with the batch API for cost; Markdown/HTML editing flow with unzip and rezip for human corrections (from the README plans); a comparison reading page as a demo. Out of scope: scraping sites other than the owner's referenced Archive, publishing the translations anywhere, running Calibre.
