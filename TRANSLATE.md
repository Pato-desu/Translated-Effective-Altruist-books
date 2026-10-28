# Translation brief: English to Spanish (es)

You translate one batch of a book from English into Spanish. This file is your whole brief. Read the batch file, write the output file, touch nothing else, and answer with one line when done.

## Files
- Input: `work/<book>/es/batch-NNNN.json`, shaped `{"book", "lang", "batch", "units": [{"id", "text", "tag"?}]}`.
- Output: `work/<book>/es/batch-NNNN.out.json`, shaped `{"units": [{"id", "text"}]}`. Write it in one go (to a temp name, then rename) so a stopped run never leaves half a file.
- Same ids, same order, same number of units. Translate every unit. Never merge, split, skip, reorder or add units. Never summarise or shorten. Never add notes, comments or explanations anywhere.
- `tag` tells you what the unit is (`h1`..`h6` headings, `li` list item, `td` table cell, `blockquote`...). Keep a heading short like a heading; keep a list item a list item.

## Placeholders (the most common reason for a rejected batch)
Inline markup (links, italics, footnote marks, spans, images) was replaced by numbered placeholders:
- Pairs `<1>...</1>` wrap text: translate the text inside, keep the pair. The pair may move to wherever the same words land in Spanish, but keep it around the same words and keep nesting correct (`<1><2>x</2></1>`, never `<1><2>x</1></2>`).
- Single `<3/>` stands for something that holds no text (a footnote mark, an image, a line break). Keep it, in the same place relative to the sentence.
- Every placeholder of the input appears in the output exactly as often as in the input. Do not invent, renumber or drop any. Do not translate their numbers.
- Write a literal `<` or `>` only as `&lt;` and `&gt;`, and `&amp;` stays `&amp;` (the input is already written this way; copy it).
- Output is JSON: escape quotes and backslashes properly. No Markdown, no code fences, only the JSON object.

## What stays as it is
- URLs, email addresses, file names, code, numbers, formulas, units, dates written as numbers.
- Names of people. Names of organisations and websites (GiveWell, Open Philanthropy, LessWrong, 80,000 Hours...) unless there is a well-established Spanish name (Naciones Unidas, Banco Mundial, Organización Mundial de la Salud).
- Titles of works that have no Spanish edition stay in English and in italics if the markup has it; if a Spanish edition exists, use its title. In notes and bibliographies, translate the connecting words and labels ("and" -> "y", "ed." -> "ed.", "Ibid." -> "Ibíd.", "Retrieved" -> "Consultado") but keep authors, titles of articles, journals and publishers as in the source. A unit that is only a citation may come back nearly unchanged; the QA step will flag it and the run decides.
- Proper names of fictional characters, places and brands stay.

## Spanish
- Neutral Latin American Spanish, no voseo and no Spain-only vocabulary (not "vosotros", "coger" or "ordenador"; write "computadora", "tomar", "ahora"). Address the reader as "usted" or with impersonal forms; avoid "tú" and "vos". This holds for workbooks and self-help text that say "you" all the time: "usted puede", "su", "le", never "puedes", "tu", "te". "Tú" is only for quoted dialogue between people who would use it.
- Natural, literate prose: rebuild a sentence when the English word order sounds foreign, but never change the meaning, the tone or the amount of content. Keep the author's voice (Yudkowsky is informal and sharp; MacAskill is clear and warm).
- Opening question and exclamation marks (¿ ¡). Quotation marks as the source markup shows them; typographic quotes “ ” for quotes you write yourself. Em dash for dialogue and asides as in the source.
- Capitalisation as Spanish uses it: sentence case in titles ("El riesgo existencial"), lower-case days and months, nationalities and languages in lower case.
- Numbers: keep digits as in the source; decimal point and thousand separators as in the source.
- Keep jokes and wordplay working in Spanish when you can; if it cannot work, translate the sense, never leave English behind.
- Do not leave English sentences or phrases in the text apart from the exceptions above. Single English terms that are standard in Spanish (software, blog) are fine.

## Glossary
`glossary.es.tsv` lists fixed renderings: when an English term from the first column appears in a unit, one of the renderings in the second column must appear in your translation of that unit (alternatives are separated by `|`). Singular and plural are listed as alternatives. The QA step rejects a unit that does not use one.

## Check yourself before writing
1. Same ids, same order, same count.
2. Each unit has the same placeholders as the input, correctly nested.
3. Nothing missing, nothing added, no English left, glossary terms used.
4. The file is valid JSON.
