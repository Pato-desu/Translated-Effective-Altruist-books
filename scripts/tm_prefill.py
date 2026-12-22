"""Translation-memory prefill and a dry QA check for translator subagents.

prefill <jobs.json> <out_jobs.json> <prefill_dir>
    For each job ({"batch", "out", ...}, as printed by `mini.py next`) write
    <prefill_dir>/pre-<batch path with / as _> = {unit id: Spanish} for every unit whose
    source text is identical to a unit of an already passing batch anywhere under work/.
    Only units of 25+ characters are reused: short units (PDF lines, single words, math)
    change meaning with context. Adds "prefill" and "rem" (characters left) to each job.
    On the Wild Animal Initiative pages (shared navigation and footer) this filled ~60% of
    units and cut subagent cost by about half.
check <batch.json> <out.json>
    QA of one output with the glossary and the folder's qa-accept.txt; touches no
    dispatcher state, so translators can self-check before the run collects.
"""
from __future__ import annotations

import glob
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa  # noqa: E402

MIN_LEN = 25


def build_tm(root: str = "work") -> dict[str, str]:
    tm: dict[str, str] = {}
    for o in glob.glob(f"{root}/*/es/batch-*.out.json"):
        b = o.replace(".out.json", ".json")
        q = o.replace(".out.json", ".qa.json")
        if not (os.path.exists(b) and os.path.exists(q)):
            continue
        try:
            if not json.load(open(q, encoding="utf-8")).get("ok"):
                continue
            src = {u["id"]: u["text"] for u in json.load(open(b, encoding="utf-8"))["units"]}
            for u in json.load(open(o, encoding="utf-8"))["units"]:
                s = src.get(u["id"])
                if s and len(s) >= MIN_LEN and s != u["text"]:
                    tm.setdefault(s, u["text"])
        except (ValueError, KeyError, TypeError):
            continue
    return tm


def prefill(jobs_path: str, out_path: str, pdir: str) -> None:
    tm = build_tm()
    jobs = json.load(open(jobs_path, encoding="utf-8"))
    os.makedirs(pdir, exist_ok=True)
    for j in jobs:
        units = json.load(open(j["batch"], encoding="utf-8"))["units"]
        pre = {u["id"]: tm[u["text"]] for u in units if u["text"] in tm}
        j["prefill"] = os.path.join(pdir, "pre-" + j["batch"].replace("/", "_"))
        json.dump(pre, open(j["prefill"], "w", encoding="utf-8"), ensure_ascii=False)
        j["rem"] = sum(len(u["text"]) for u in units if u["id"] not in pre)
    json.dump(jobs, open(out_path, "w", encoding="utf-8"))
    print(f"tm {len(tm)} units; {len(jobs)} jobs; {sum(j['rem'] for j in jobs)} characters left to translate")


def check(batch_path: str, out_path: str) -> int:
    b = Path(batch_path)
    batch = json.loads(b.read_text(encoding="utf-8"))
    out = json.loads(Path(out_path).read_text(encoding="utf-8"))
    acc = b.parent / "qa-accept.txt"
    ids = acc.read_text(encoding="utf-8").split() if acc.exists() else []
    r = qa.check_batch(batch, out, "es", glossary=qa.load_glossary("glossary.es.tsv"), accept_ids=ids)
    print("PASS" if r.ok else "FAIL")
    for e in r.errors[:40]:
        print("E", e)
    return 0 if r.ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["prefill"] and len(a) == 4:
        prefill(a[1], a[2], a[3])
    elif a[:1] == ["check"] and len(a) == 3:
        sys.exit(check(a[1], a[2]))
    else:
        print(__doc__)
        sys.exit(2)
