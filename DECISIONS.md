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
### D2 · How Claude translates in the cloud · 12 (I3 U2 L2) · review at the next gate
- A) The routine run hands batch JSON files to subagents with `model: haiku` and low effort, then runs QA; failed batches retry once, then escalate to Sonnet (default: no key, cheapest, uses the plan's usage). M1.3 proves whether the routine honours the model and effort settings; if it does not, the run translates itself at its own model, with a smaller batch cap.
- B) Anthropic API with the owner's key in the routine environment (batch API halves the price and model choice is exact, but it needs a key and billing: owner-only).
- C) Calibre plus computer use on the owner's PC (rejected: not cloud, fragile).
### D6 · Copyright and licences · 12 (I3 U2 L2) · review at the next gate
Rationality: From AI to Zombies is CC BY-NC-SA (translation allowed with attribution, non-commercial, same licence). Doing Good Better is a published book whose translation rights belong to the author and publisher; the repo already holds both the original and the translation. The EA Archive post states no licence for its contents. Default: keep going as the owner has, add an attribution and licence note per book to the README, and for each new book record in `sources.md` where it came from and what is known about its licence. Books with a clearly restrictive licence are not translated; they are listed in INBOX for the owner. This is a flag, not a block.
### D9 · Getting new books from the EA Archive Drive · 12 (I3 U2 L2) · review at the next gate
The README's EA Archive post links to a public Google Drive (a 2 GB core zip and the full folder; mostly HTML and PDF, few EPUBs).
- A) One book at a time, fetched by file id through the routine's read-only Drive connector, else by public download if the cloud network allows it; never the whole archive (default: no PC, no key; M1.1 finds out which route works).
- B) The owner drops chosen files into `inbox/` (always works, costs the owner a minute per book).
- C) Download the 2 GB zip in the cloud (rejected: too big for a run and far more than needed).
Which books to translate next is Claude's choice from the Archive's EA Handbook and the owner's README plans, ordered by shortness and licence clarity, and shown in INBOX for veto.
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
