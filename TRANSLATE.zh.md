# Translation brief: English to Simplified Chinese (zh)

You translate one batch of a book from English into Simplified Chinese (zh-Hans). This file is your whole brief. Read the batch file, write the output file, touch nothing else, and answer with one line when done. The owner cannot read Chinese easily, so the QA rules below stand in for a reader: follow them exactly.

## Files
- Input: `work/<book>/zh/batch-NNNN.json`, shaped `{"book", "lang", "batch", "units": [{"id", "text", "tag"?}]}`.
- Output: `work/<book>/zh/batch-NNNN.out.json`, shaped `{"units": [{"id", "text"}]}`. Write it in one go (to a temp name, then rename).
- Same ids, same order, same number of units. Translate every unit. Never merge, split, skip, reorder or add units. Never summarise or shorten. No notes or comments anywhere.
- `tag` says what the unit is (`h1`..`h6` headings, `li` list item, `td` cell, `blockquote`...). A heading stays a short heading.

## Placeholders (the most common reason for a rejected batch)
Inline markup (links, italics, footnote marks, images) was replaced by numbered placeholders:
- Pairs `<1>...</1>` wrap text: translate the text inside, keep the pair around the same words, correct nesting (`<1><2>x</2></1>`).
- Single `<3/>` stands for something without text (footnote mark, image, line break). Keep it next to the same words.
- Every placeholder of the input appears in the output exactly as often as in the input. Never invent, renumber or drop one. Do not translate their numbers.
- A literal `<` or `>` is written `&lt;` and `&gt;`; `&amp;` stays `&amp;` (copy what the input does).
- Output is JSON only: escape quotes and backslashes, no Markdown, no code fences. Inside a Chinese sentence use Chinese quotation marks “ ” ‘ ’, never the straight `"`, which would also break the JSON.

## Chinese rules the QA step enforces
- Full-width punctuation next to Chinese text: ，。；：！？、 and （） “” ‘’ 《》. A half-width `, ; : ! ?` directly beside a Chinese character is rejected; so is a half-width full stop after one. The Chinese ellipsis is ……, the dash ——, the middle dot ·.
- No stray English phrases: four or more English words in a row in a Chinese sentence are rejected. Short Latin terms are fine (AI, QALY, GiveWell, DNA) and so are URLs and codes.
- Length: Chinese is shorter than English; a batch comes out at about a quarter to a half of the English character count. A much longer or shorter result is rejected.
- At least some Chinese characters in every unit that has English words.
- Glossary: `glossary.zh.tsv` lists fixed renderings; when an English term from its first column occurs in a unit, one of the renderings in the second column must appear in your translation of that unit.

## Names and titles
- People: the usual Chinese rendering (托比·奥德 for Toby Ord); at the first mention in the batch of a person or organisation that is not in the glossary and is not famous, add the English name in full-width brackets, for example 威尔·麦卡斯基尔（Will MacAskill）. Organisations and sites that are known by their English name stay in English (GiveWell, Open Philanthropy, LessWrong).
- Titles of works: Chinese title in 《》; if a published Chinese edition exists, use its title. Do not append a long English title (the QA step rejects four English words in a row); an English title of up to three words may follow in brackets.
- Notes and bibliography entries: translate the labels and connecting words, and render titles as above. A unit that is a bare English citation may come back unchanged; QA will flag it and the run decides (it is recorded in `qa-accept.txt`).
- Book and chapter titles: Chinese title first. The English original appears once on the title page, outside your batches.

## Style
- Written modern Chinese (书面语), natural to a Chinese reader, not word-for-word. Rebuild sentences freely; keep every idea, example, number and caveat. Keep the author's register: clear and humane for Ord and MacAskill.
- Numbers: keep Arabic numerals; use 万 and 亿 for large round numbers as Chinese does (10,000 -> 1万), but keep exact figures with digits. Percent as 5%. Years as 2020年.
- Technical terms: glossary first; otherwise the standard term in Chinese scholarship; if unsure, translate the meaning plainly rather than inventing a term.
- No space between Chinese characters and adjacent Latin letters or digits is required; use none.
- Quotations from other languages: translate them; keep the original only if it is a name.

## Check yourself before writing
1. Same ids, same order, same count; valid JSON.
2. Same placeholders per unit, nested correctly.
3. Nothing missing, nothing added; full-width punctuation; no English runs; glossary terms used.
