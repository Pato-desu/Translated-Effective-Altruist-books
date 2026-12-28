"""QA gate for translated batches (SPEC F4). A batch passes only with no errors.

Checks: ids match, placeholders match and nest, length ratio, source language left in the output,
glossary terms, and for Chinese the CJK rules (full-width punctuation, stray English runs)."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import config
from segment import TOKEN, tokenize, placeholder_multiset, visible_text

EN_STOP = set("""the and of to is that with was are this which you your they have from been would there their
 were has had will its our not but what when who whom these those than then them into about because while
 also more most such only over very can could should does did how why where each other some any""".split())
_WORD = re.compile(r"[A-Za-z][A-Za-z'’]*")
# PDF text often breaks URLs as "https:/ /host" (2026-11-20): match that form too, so a repaired URL
# in the output and the broken one in the source both drop out of the length ratio.
_URL = re.compile(r"https?:/ ?/\S+|www\.\S+|\S+@\S+\.\S+")
_CJK = re.compile(r"[㐀-鿿豈-﫿]")
_CJK_RANGE = r"㐀-鿿豈-﫿"


@dataclass
class Result:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_json(self) -> dict:
        return {"ok": self.ok, "errors": self.errors, "warnings": self.warnings}


def parse_out(obj) -> tuple[dict[str, object], list[str]]:
    """Accepted shapes: {"units":[{"id","text"}]}, {"units":{id:text}}, [{"id","text"}], {id:text}.
    Returns (id -> text, duplicate ids)."""
    if isinstance(obj, dict) and "units" in obj:
        obj = obj["units"]
    out: dict[str, object] = {}
    dups: list[str] = []
    if isinstance(obj, dict):
        items = list(obj.items())
    elif isinstance(obj, list):
        items = []
        for u in obj:
            if not isinstance(u, dict) or "id" not in u:
                raise ValueError("each output unit needs an 'id'")
            items.append((u["id"], u.get("text")))
    else:
        raise ValueError("output must be a JSON object or list")
    for k, v in items:
        if k in out:
            dups.append(k)
        out[k] = v
    return out, dups


def load_glossary(path: str | Path | None) -> list[tuple[str, list[str]]]:
    """TSV: english<TAB>rendering[|alt rendering]<TAB>note. Lines starting with # are ignored."""
    if not path or not Path(path).is_file():
        return []
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) >= 2 and cols[0].strip() and cols[1].strip():
            rows.append((cols[0].strip(), [r.strip() for r in cols[1].split("|") if r.strip()]))
    return rows


def _clean(s: str) -> str:
    return _URL.sub(" ", visible_text(s))


def _en_ratio(s: str) -> tuple[int, float]:
    words = _WORD.findall(_clean(s))
    if not words:
        return 0, 0.0
    return len(words), sum(1 for w in words if w.lower().strip("'’") in EN_STOP) / len(words)


def _vlen(s: str, lang: str) -> int:
    t = _clean(s)
    # Whitespace runs count as one space: layout whitespace in HTML markup is not content (2026-11-16)
    return len(re.sub(r"\s+", "", t)) if lang == "zh" else len(re.sub(r"\s+", " ", t).strip())


def _nesting_error(s: str) -> str | None:
    stack: list[int] = []
    for kind, v in tokenize(s):
        if kind == "open":
            stack.append(v)
        elif kind == "close":
            if not stack or stack[-1] != v:
                return f"placeholder </{v}> closes out of order"
            stack.pop()
    return f"placeholder <{stack[-1]}> is never closed" if stack else None


_CJK_PUNCT_RULES = [
    (re.compile(rf"[{_CJK_RANGE}][,;:!?]"), "half-width , ; : ! ? after a Chinese character (use full-width)"),
    (re.compile(rf"[,;:!?][{_CJK_RANGE}]"), "half-width , ; : ! ? before a Chinese character (use full-width)"),
    (re.compile(rf"[{_CJK_RANGE}]\.(?:\s|$)"), "half-width full stop after a Chinese character (use 。)"),
]
_CJK_WARN_RULES = [
    (re.compile(rf"[{_CJK_RANGE}]\(|\)[{_CJK_RANGE}]"), "half-width parentheses next to Chinese text (prefer （）)"),
    (re.compile(rf"[{_CJK_RANGE}]\"|\"[{_CJK_RANGE}]"), "straight quotes next to Chinese text (prefer “”)"),
]
_LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z'’.-]*(?:[  ]+[A-Za-z][A-Za-z'’.-]*){3,}")


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
# named/numeric entities beyond the five XML ones (&eacute; left in a .txt output reaches the reader as is)
_ENTITY = re.compile(r"&(?!(?:lt|gt|amp|quot|apos);)(?:[A-Za-z]+|#\d+|#x[0-9A-Fa-f]+);")
# accents mangled into placeholders or URL escapes (a Gemini batch wrote "mill%%%n" / "mill%00f3n")
_MANGLED = re.compile(r"%%%|%00[0-9A-Fa-f]{2}|(?<=[A-Za-záéíóúñ])%%(?=[A-Za-záéíóúñ])|(?<=[A-Za-záéíóúñ])%[0-9A-Fa-f]{2}(?=[A-Za-záéíóúñ])"
                      r"|(?<=[a-z])%[a-z]|(?<![\w%])%[a-z]{2,}"  # also "reducci%%n" (2026-12-22), "b%asicamente", "%verdad" (2026-12-25)
                      r"|%#\d{2,5};")  # numeric entity with '%' for '&': "poblaci%#243;n" (2026-12-27)
# accents mangled into the digit 3 (or 1) or a bare escape (Gemini 2026-12: "investigaci3n", "m3s", "f3n", "u00f3n", "gustar1a")
_DIGIT_ACCENT = re.compile(r"[a-záéíóúñ](?:3+|1)[a-záéíóúñ]|(?<![\\\w])u00[ef][0-9a-f]"
                           r"|(?<![/\w])[A-Za-záéíóúñ]+3/|(?<![\w/])3/[A-Za-záéíóúñ]")  # also "evit3/", "3/cu3/nto" (2026-12-28)
# scripts that never belong in Spanish output (a Gemini slip once put Arabic words into a sentence)
_FOREIGN_ES = re.compile(r"[\u0400-\u04ff\u0590-\u06ff\u0900-\u097f\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]")


def unspace(s: str) -> str:
    """Collapse letter-spaced PDF text ("T h e  f u t u r e" -> "The future"); other text is returned as is.
    Some PDF exports space every letter and use a double space between words, which doubles the source
    length and would make every faithful translation fail the length ratio."""
    toks = [x for x in s.split(" ") if x]
    if len(toks) < 6 or sum(len(x) == 1 for x in toks) < 0.8 * len(toks):
        return s
    return re.sub(r" ", "", re.sub(r" {2,}", "\x00", s)).replace("\x00", " ")


def check_batch(batch: dict, out, lang: str, glossary=None, accept_ids=()) -> Result:
    cfg = config.lang_cfg(lang)
    lo, hi = cfg["length_ratio"]
    slo, shi = cfg["unit_slack"]
    res = Result()
    glossary = glossary or []
    accept = set(accept_ids)
    try:
        texts, dups = parse_out(out)
    except ValueError as e:
        res.errors.append(f"unreadable output: {e}")
        return res
    src = {u["id"]: u["text"] for u in batch["units"]}
    for d in dups:
        res.errors.append(f"{d}: id appears twice in the output")
    for i in src:
        if i not in texts:
            res.errors.append(f"{i}: missing from the output")
    for i in texts:
        if i not in src:
            res.errors.append(f"{i}: id is not in the batch")
    tot_src = tot_out = 0
    for uid, s in src.items():
        t = texts.get(uid)
        if t is None and uid in texts:
            res.errors.append(f"{uid}: text is null")
            continue
        if uid not in texts:
            continue
        if not isinstance(t, str):
            res.errors.append(f"{uid}: text is not a string")
            continue
        if not t.strip():
            res.errors.append(f"{uid}: empty translation")
            continue
        # placeholders
        ps, pt = placeholder_multiset(s), placeholder_multiset(t)
        if ps != pt:
            missing = sorted(set(ps - pt))
            extra = sorted(set(pt - ps))
            fmt = lambda toks: ", ".join(f"{'/' if k == 'close' else ''}{v}{'/' if k == 'empty' else ''}" for k, v in toks)
            res.errors.append(f"{uid}: placeholders differ (dropped: {fmt(missing) or '-'}; extra: {fmt(extra) or '-'})")
        else:
            nest = _nesting_error(t)
            if nest:
                res.errors.append(f"{uid}: {nest}")
        if "<" in TOKEN.sub("", t):
            res.errors.append(f"{uid}: stray '<' in the text (write &lt; for a literal one)")
        # control characters the source lacks (a translator that mangled accents into \x10)
        if len(_CTRL.findall(t)) > len(_CTRL.findall(s)):
            res.errors.append(f"{uid}: control characters not in the source (mangled letters?)")
        if len(_ENTITY.findall(t)) > len(_ENTITY.findall(s)):
            res.errors.append(f"{uid}: HTML entities not in the source (write the characters themselves)")
        if len(_MANGLED.findall(t)) > len(_MANGLED.findall(s)):
            res.errors.append(f"{uid}: mangled letters ('%%%' or '%00xx') not in the source")
        if lang == "es" and len(_DIGIT_ACCENT.findall(t)) > len(_DIGIT_ACCENT.findall(s)):
            res.errors.append(f"{uid}: letters mangled into '3' or 'u00xx' (\"investigaci3n\") not in the source")
        if lang == "es" and len(_FOREIGN_ES.findall(t)) > len(_FOREIGN_ES.findall(s)):
            res.errors.append(f"{uid}: characters of another script not in the source")
        ls, lt = _vlen(unspace(s), lang), _vlen(t, lang)
        if uid not in accept:  # accepted units (references, garbled source) do not count toward the batch ratio
            tot_src += ls
            tot_out += lt
        if ls >= 40 and lt and uid not in accept:
            r = lt / ls
            if not (lo * slo <= r <= hi * shi):
                res.errors.append(f"{uid}: length ratio {r:.2f} is implausible (expected about {lo}-{hi})")
        # source language left in the output
        if uid not in accept:
            s_u, t_u = s, t
            for term, renderings in glossary:  # kept names (Giving What We Can) are not English left behind
                if term.lower() in (r.lower() for r in renderings) and term in t_u:
                    s_u, t_u = s_u.replace(term, " "), t_u.replace(term, " ")
            res.errors.extend(f"{uid}: {m}" for m in _untranslated(s_u, t_u, lang))
        # glossary (terms inside URLs do not count)
        low_t, low_s = visible_text(t).lower(), _URL.sub(" ", visible_text(s)).lower()
        # names kept as they are (Open Philanthropy) hide the shorter terms inside them (philanthropy)
        for term, renderings in glossary:
            if term.lower() in (r.lower() for r in renderings) and term.lower() in low_t:
                low_s = re.sub(r"\s+".join(map(re.escape, term.lower().split())), " ", low_s)
        for term, renderings in ([] if uid in accept else glossary):
            if re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", low_s):
                if not any(r.lower() in low_t for r in renderings):
                    res.errors.append(f"{uid}: glossary term '{term}' should be rendered as '{' | '.join(renderings)}'")
        if lang == "zh":
            vt = visible_text(t)
            for rx, msg in _CJK_PUNCT_RULES:
                if rx.search(vt):
                    res.errors.append(f"{uid}: {msg}")
            for rx, msg in _CJK_WARN_RULES:
                if rx.search(vt):
                    res.warnings.append(f"{uid}: {msg}")
    if tot_src >= 200 and tot_out:
        r = tot_out / tot_src
        if not (lo <= r <= hi):
            res.errors.append(f"batch length ratio {r:.2f} is outside {lo}-{hi}")
    return res


def _untranslated(s: str, t: str, lang: str) -> list[str]:
    msgs = []
    n_src, r_src = _en_ratio(s)
    cs, ct = _clean(s).strip(), _clean(t).strip()
    words_src = len(_WORD.findall(cs))
    if cs and cs == ct and words_src >= 4 and r_src >= 0.1:
        return ["output is identical to the English source"]
    if lang == "es":
        n, r = _en_ratio(t)
        if (n >= 6 and r >= 0.2) or (3 <= n < 6 and r >= 0.34):
            msgs.append(f"looks untranslated: {r:.0%} of {n} words are English function words")
    elif lang == "zh":
        has_cjk = bool(_CJK.search(ct))
        if words_src >= 3 and not has_cjk:
            msgs.append("no Chinese characters in the output")
        elif _LATIN_RUN.search(ct):
            msgs.append(f"stray English phrase left: '{_LATIN_RUN.search(ct).group(0)[:50]}'")
    return msgs
