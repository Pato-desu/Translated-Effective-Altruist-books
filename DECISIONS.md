# EA books translation: Decisions
Score = Impact × Uncertainty × Lock-in (each 1–3). 12+ ask the owner (here: keep the default and review at the next gate) · 6–11 owner review (default applied) · 1–5 decided.
To change a decision, write "ea-books-translation: D1 B" (or anything) in the root FEEDBACK.md.
## Waiting for you
### D1 · Spanish variant · 12 (I3 U2 L2) · review at the next gate
The existing READMEs use rioplatense voseo ("abrí"); the books themselves read as neutral Spanish.
- A) Neutral Latin American Spanish in the books, no voseo (default: matches the existing translations and reaches the widest audience).
- B) Rioplatense Spanish for the books too.
- C) Spanish from Spain.
Target language is a parameter (`targetLang`), so adding other languages later does not change this.
### D2 · How the books get translated in the cloud · 12 (I3 U2 L2) · review at the next gate
The owner wants Claude first, a small model at low effort, with a Gemini key (`GEMINI_API_KEY_TRANSLATIONS`, in the routine's environment) as backup.
- A) Order of routes (default): 1) subagents with `model: haiku` and low effort, if the routine allows subagents; 2) the run translates batches itself with its own model, with a lower batch cap; 3) the Gemini API when the Claude routes are unavailable or the plan's usage is nearly spent. QA gates every route; failed batches retry once, then escalate (Sonnet, or a stronger Gemini model). Finding on 2026-10-21: the routine's allowed tools have no subagent tool, so route 1 probably does not exist today; M1.3 proves it and measures cost, and Gemini may end up doing most of the volume.
- B) Gemini as the main route, Claude only for QA and repairs (cheapest; the same family as the old translations, which the owner called a first draft).
- C) Anthropic API with a key (exact model choice and batch discounts; needs another key and billing: owner-only).
- D) Calibre plus computer use on the owner's PC (rejected: not cloud, fragile).
The Gemini key is used only through the environment variable and is never printed, logged or committed.
### D6 · Copyright and licences · 12 (I3 U2 L2) · review at the next gate
Rationality: From AI to Zombies is CC BY-NC-SA (translation allowed with attribution, non-commercial, same licence). Doing Good Better is a published book whose translation rights belong to the author and publisher; the repo already holds both the original and the translation. The EA Archive post states no licence for its contents. Default: keep going as the owner has, add an attribution and licence note per book to the README, and for each new book record in `sources.md` where it came from and what is known about its licence. Books with a clearly restrictive licence are not translated; they are listed in INBOX for the owner. This is a flag, not a block.
### D9 · Getting material from the EA Archive Drive · 6 · owner's order
The owner set the order on 2026-10-21: 1. Main content mini (129 MB, plain text), 2. Non-EA stuff for the post-apocalypse (21 GB), 3. Main content (2 GB zip, about 3 GB unpacked). The Audio folder is not in the list and is ignored.
- Files are read one at a time through the routine's read-only Drive connector, which lists the folder today (checked 2026-10-21). Never the 2 GB zip. If the connector cannot read a file, `inbox/` drops are the fallback.
- Inside a folder, Claude picks the order: short files first, then those with a clearer licence; the plan is in `sources.md` and shown in INBOX for veto.
- Finishing the whole archive is unrealistic at the batch cap; the order decides what gets done first.
### D11 · Going public · 12 (I3 U2 L2) · review at the next gate
The original repo is public; this project lives in the private AutoAutoDev repo. Publishing to the public web is an owner-only action in the protocol, so by default nothing goes public without one click.
- A) The routine mirrors finished work to the public repo Pato-desu/Translated-Effective-Altruist-books on a `claude/publish` branch; the owner merges it on GitHub (default). Needs the routine to reach that repo: add it as a second repository of the routine and grant the Claude GitHub App on it (owner step, about 3 minutes, in INBOX).
- B) Same, but the run may push straight to `main` of the public repo (the owner authorizes this in the routine prompt, as for butler; may need unrestricted branch pushes enabled for the routine).
- C) Make this project its own public repo and have the routine work there (rejected: breaks the one-repo portfolio).
Until the owner does the access step, the translations stay in the private repo and are not lost.
### D12 · No format conversion · 4 · owner · plain text and HTML are translated in their own format; PDFs are skipped and listed. EPUB stays for the two existing books.
## Decided
### D3 · Do not redo the existing translations · 8 · Claude · the existing Spanish books (Gemini 2.5 / Flash Lite) are kept. Only gaps are translated; quality work targets the worst batches found by QA and the sample review. Reason: full retranslation of Rationality is the most expensive thing in the project and not clearly better. Write "redo <book>" in FEEDBACK.md to change it.
### D4 · Index and Notes of Doing Good Better · 6 · Claude · translate the end of Notes (reference titles stay in English, only the explanatory text is translated). The Index keeps English terms with the Spanish term added in parentheses only where cheap; EPUBs have no page numbers.
### D5 · No demo page · 4 · Claude · the output is EPUB files and reports, there is nothing to run in a browser. The hub card shows progress; all demo slots are taken anyway.
### D7 · Batch size · 5 · Claude · 8,000 characters, as the owner used for Rationality; batches stay cheap to retry.
### D8 · Translate by units, not whole files · 5 · Claude · paragraph-level units with numbered inline placeholders (`<1>text</1>`). Reason: keeps links, footnotes and ids exact, which was the old plugin's weakness.
### D10 · README tells the truth about the method · 4 · Claude · the README says the existing translations came from Calibre + Ebook Translator + Gemini, and that all new work and repairs use the cloud pipeline with Claude. It is updated again when the pipeline's first results land.
## Technical choices (Claude's, for the record)
- Python with lxml: robust XHTML parsing, available on PyPI in the cloud.
- Committed batch files as translation memory: resumable runs, and reviewable diffs.
- No epubcheck (needs Java): own structural checks instead.
