# Digit accent leaks in Gemini output (2026-12-22)

Gemini sometimes writes every accented letter of a batch as the digit `3` (`investigaci3n`, `m3s`, `pol3tica`) and, more rarely, as a bare escape (`u00f3n`). `qa.py` did not catch it until 2026-12-22, so such batches passed QA and were published. `qa.py` now rejects a Spanish unit with more `letter3letter` or `u00xx` sequences than its source (`tests/test_qa.py::test_digit_accent_leaks_rejected`).

`python scripts/fix_accents.py [--apply] <file>...` repairs a text or `.out.json` file: it decodes `u00xx`, and for each word with a `3` between letters tries á é í ó ú ñ ü and keeps the candidate that appears most often in the clean texts of `Español/` (words with no match stay as they are and are listed as unresolved). Without `--apply` it only reports.

## Fixed in this slice
- `Español/posts/2110.08058.txt` (63 lines; `work/2110-08058/es/batch-0007.out.json`), `Español/posts/2012.02096.txt` (70 lines; `work/2012-02096/es/batch-0003.out.json`): 0 unresolved, batches re-collected and passing.
- Same slice, with `fix_accents.py --apply` on the published file and the leaking `.out.json` files, then `collect` (all repaired batches pass): `2103.03386.txt` (50), `2103.04551.txt` (77), `Backyard_20food_20production_20in_20pandemics.pdf.txt` (86), `Christian-Tarsney_Exceeding-expectations-...txt` (32), `Mehmood-Naseer-Chen-Training-effective-altruism.txt` (16), `Philip-Trammell-and-Anton-Korinek_economic-growth-under-transformative-ai.txt` (73), `Working-paper-10-Christian-Tarsney.txt` (67), `s41598-022-05729-3.txt` (22). Words the vocabulary could not resolve were fixed by hand: `volvi3bamos` volvíamos, `suced1a` sucedía (Gemini also used `1`), `atrofiar3n` atrofiarán, `aument3` aumentó, `marroqu3es` marroquíes, `se3al3` señaló, `3deber3amos` ¿deberíamos (`¿` became `3` too).
- Note: Trammell & Korinek batch 18 has never passed QA (3 failed Gemini attempts, before this slice) although the file is published; check it in M4.10.

## Fixed 2026-12-22 (fourth slice): nothing left to repair
- `foods-10-02040.txt`: batches 6, 7, 9, 10 re-translated (6 with gemini-2.5-flash, 7 with `gemini_chunked.py`, 9-10 with flash-lite), all pass QA, then `archive.py finish --force`.
- Another variant: a doubled digit (`interacci33n`, `prote33na`) slipped past the single-`3` rule in the first re-run of nihms batch 15; `_DIGIT_ACCENT` now matches `3+` (test added) and the batch was re-run in chunks.
- `nihms-1570273.txt`: batches 1, 7, 15 re-translated (flash-lite repeated the leak on 1 and 7; 1 with 2.5-flash plus five disclaimer lines translated by hand, 7 with `gemini_chunked.py` after 2.5-flash shifted PDF lines), all pass.
- `summer-interns.txt`: no leak; the 9 "changes" were asset ids in the HTML.
- New pattern: `reducci%%n` (two `%`, `ﬁ` too: `justi%%caci%%n`) passed QA; `qa.py` `_MANGLED` now also rejects `%%` between letters (test added). One published paper had it: Tarsney, *Exceeding expectations*, batch 18 re-run with `gemini_chunked.py` (two reference lines swapped back by hand).
- Trammell & Korinek batch 18 (never passed) re-run with `gemini_chunked.py`, passes; file re-finished.
- Scan of every plain-text file in `Español/posts/`: no `3` or `%%` accent leaks left.

About 60 Wild Animal Initiative and Vox HTML pages show 1-3 "changes" in the dry run; those are base64/asset ids inside markup (`acc3a`), not leaks. Do not run `--apply` on them.

Steps per file: dry run, read the changed lines, `--apply` on the published file and on the matching `work/<slug>/es/batch-*.out.json` (grep for `[a-z]3[a-z]`), then `epub.py collect <source> es` so the dispatcher records the new output.
