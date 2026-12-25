# Accented letters written as a bare `%` in Spanish batch outputs

Generated 2026-12-25 by the slice that added the QA rule (scripts/qa.py `_MANGLED`: a `%` between
lowercase letters, or a `%` that starts a lowercase word, when the source has fewer of them).
Gemini sometimes wrote every non-ASCII character of a batch as `%` (`b%asicamente`, `traducci%n`,
`%verdad?`, `%OGM%` for «OGM»). These units passed QA before the rule existed.

| work folder | batch | units | published file | fix |
|---|---|---|---|---|
| suffering-focused-ethics | 0018 | 15 | Español/suffering-focused-ethics.epub | chunked Gemini re-run of the batch, EPUB rebuilt from the batches (only ch001 changed) |
| 1688259772-bicchieri | 0002 | 8 | Español/posts/1688259772_bicchieri.txt | chunked Gemini re-run, units replaced |
| 2008-02275 | 0002 | 60 | Español/posts/2008.02275.txt | chunked Gemini re-run, units replaced (length ratios checked) |
| fpls-12-630396 | 0005 | 102 | Español/posts/fpls-12-630396.txt | letters restored in place: each `%` word matched against words of the published Spanish corpus (`%` = one non-ASCII character), quotes as « », `N%` as `N.º`, `allanar%n` by hand |
| byrne-hobart | 0011 | (new file) | - | the first chunked re-run had the leak; a second re-run was clean |

Not a leak: 9475db-78d4ea33d14746dc98622c2e6fa85e72 batch 0013 unit c000u0045 is a URL with `%20` escapes.
