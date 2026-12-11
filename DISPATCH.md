# Dispatcher: how a run translates batches

The run (the main session) is the dispatcher. `scripts/dispatch.py` keeps the state and the rules; the
`epub.py` commands below are its interface. State is `work/<book>/<lang>/dispatch.json`, committed with the
batches, so any run can resume. Batches are produced by `epub.py split`; a book is done when every batch
has an `.out.json` that passes QA, and then `epub.py merge` builds the file.

## The loop (one run, one book and language)
1. `python scripts/epub.py begin <book> <lang>` starts the run: it resets the per-run counters. Do this once
   at the start of the run, not on a resume after a crash within the same run.
2. `python scripts/epub.py status [<book> <lang>]` shows batches passed, to retry, pending, stuck, attempts used
   against the cap and disabled routes.
3. `python scripts/epub.py next-batches <book> <lang> --claim --json [--limit N] [--routes subagent,self,gemini]`
   returns the work for now: retries first, then pending batches in order, each with the `route`, `model`
   and `step` to use. There is no run cap (`config.MAX_BATCHES_PER_RUN` is 10**6): keep going in waves until nothing is left or the plan's usage limit cuts the run off. Retries still use their ladder steps.
   `--claim` marks them in flight so a second call does not hand them out again. After a crash add `--reclaim`:
   claims of this run that never got an output are offered again and not counted twice. `--only 1-5` restricts the choice.
4. Do the translation (routes below). Every translator writes `work/<book>/<lang>/batch-NNNN.out.json`,
   atomically (write a temp file, rename), as `{"units":[{"id","text"}]}`.
5. `python scripts/epub.py collect <book> <lang>` runs QA on every new output and records the attempt (pass or
   fail, route, model). `next-batches` does this too before it answers. Never copy a failing output anywhere.
6. Repeat 3 to 5 until `next-batches` says nothing is left. After every wave (about 20 batches) commit `work/` (explicit paths) and push, because the usage limit can end the run at any moment and pushed work is never lost. Do not stop early to save usage.
7. When `status` shows 100% passed, `epub.py merge`, `check`, `audit`.

## Retry, escalate, fall back
The ladder, per batch, each step used at most once (a step of a disabled route is skipped):

| Step | Route | Model |
|---|---|---|
| 1 | subagent | haiku, low effort |
| 2 | subagent | haiku again (retry once) |
| 3 | subagent | sonnet (escalate) |
| 4, 5 | self (the run translates the batch itself) | the run's own model, two tries, lower cap of 15 per run |
| 6, 7 | gemini | Flash-Lite, two tries (`scripts/translate_gemini.py`) |
| 8 | gemini | the stronger Gemini model |

A batch whose ladder is used up is listed as stuck in `status`: put it under Stuck in TASKS.md with the QA errors
(`batch-NNNN.qa.json`) and go on; it never goes to the owner.

Route fallback is by availability, not only by failure:
- If subagents cannot be started, or ignore the model setting in a way that costs too much, or the plan's usage
  is nearly spent: `python scripts/epub.py route disable subagent <book> <lang> --reason "..."`. The next
  `next-batches` hands out step 4 onwards. `route enable` undoes it. Python translators raise
  `dispatch.RouteUnavailable` and `run_batches` disables the route by itself.
- Gemini needs `GEMINI_API_KEY_TRANSLATIONS` in the environment; without it disable the `gemini` route.
- There is no cap per run. `--cap N` still exists to set one by hand.

## Route 1: subagents
For each batch from `next-batches`, start one subagent (several in parallel are fine) with the `model` from the
batch entry (`haiku` or `sonnet`) and low effort. Its prompt: the brief (`TRANSLATE.md` for Spanish,
`TRANSLATE.zh.md` for Chinese), the path of the batch file, the path of the output file, and "write only that
file; do not edit anything else". Do not paste the batch into the main context. Then `collect`.

## Route 2: the run itself
Read the batch file, translate, write the output file with the same rules. Use only when route 1 is disabled
or for escalations; the cap of 15 applies.

## Route 3: Gemini
`python scripts/translate_gemini.py run <book> <lang> [--limit N] [--batches 1-5]` takes the batches that
`next-batches --routes gemini` would return, writes outputs atomically and records the attempts (the key is read
from the environment and never printed; exit code 3 and a one-line message when it is empty). `list-models --pick`
lists the Flash models and saves the newest Flash-Lite and Flash to `work/gemini-models.json` (the aliases
`flash-lite` and `flash` in the ladder resolve through it). `pilot <book> <lang> --batches 1-5` translates into a
separate folder, runs QA and touches no dispatcher state. A failed request is retried with back-off on 429 and
5xx; a bad answer becomes an empty output that fails QA and moves the batch up the ladder; a refused key or an
exhausted quota disables the route. Fake-HTTP tests: `tests/test_gemini.py`.

## In Python
`dispatch.State(work_dir, lang)` offers `status()`, `next_batches()`, `collect()`, `begin()`, `disable_route()`,
and `dispatch.run_batches(state, {"subagent": fn, "self": fn, "gemini": fn})` drives translator functions
`fn(batch_json, model) -> out_json` through the whole ladder. It can be killed anywhere and called again:
a batch with a passing output is never translated again, an output written but not yet judged is judged on
the next call, and a claim without an output is redone without using up a step. Tests: `tests/test_dispatch.py`.
