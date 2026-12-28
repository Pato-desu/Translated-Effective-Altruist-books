import copy

import pytest

import qa

SRC = [
    ("a1", "The <1>effective altruism</1> movement asks how we can use our resources to help others as much as possible."),
    ("a2", "Existential risk is the possibility that humanity's future is destroyed, and we should reduce it."),
    ("a3", "See <1/> for more details about the evidence and the costs involved in the programme, which is cheap."),
    ("a4", "Chapter Two"),
]
BATCH = {"units": [{"id": i, "text": t} for i, t in SRC]}

GOOD = {
    "es": {
        "a1": "El movimiento del <1>altruismo eficaz</1> pregunta cómo podemos usar nuestros recursos para ayudar a otros tanto como sea posible.",
        "a2": "El riesgo existencial es la posibilidad de que el futuro de la humanidad sea destruido, y deberíamos reducirlo.",
        "a3": "Consulte <1/> para conocer más detalles sobre la evidencia y los costos del programa, que es barato.",
        "a4": "Capítulo dos",
    },
    "zh": {
        "a1": "<1>有效利他主义</1>运动探问我们如何运用自己的资源，尽可能多地帮助他人。",
        "a2": "生存风险是指人类的未来遭到毁灭的可能性，我们应当降低这种风险。",
        "a3": "有关证据与成本的更多细节，请参见<1/>，该项目的成本很低。",
        "a4": "第二章",
    },
}
ENGLISH = "The movement asks how we can use all of our resources to help other people as much as we possibly can."


def out_of(lang, **changes):
    d = dict(GOOD[lang])
    d.update(changes)
    return {"units": [{"id": k, "text": v} for k, v in d.items() if v is not None]}


def errors(lang, out, glossary=None, batch=BATCH):
    return qa.check_batch(batch, out, lang, glossary).errors


def has(errs, text):
    return any(text in e for e in errs)


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_good_output_passes(lang):
    res = qa.check_batch(BATCH, out_of(lang), lang)
    assert res.ok, res.errors


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_accepts_other_output_shapes(lang):
    flat = {k: v for k, v in GOOD[lang].items()}
    assert qa.check_batch(BATCH, flat, lang).ok
    assert qa.check_batch(BATCH, [{"id": k, "text": v} for k, v in flat.items()], lang).ok


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_dropped_placeholder(lang):
    bad = GOOD[lang]["a1"].replace("<1>", "").replace("</1>", "")
    e = errors(lang, out_of(lang, a1=bad))
    assert has(e, "a1: placeholders differ")


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_extra_placeholder_and_bad_nesting(lang):
    e = errors(lang, out_of(lang, a4=GOOD[lang]["a4"] + " <2/>"))
    assert has(e, "a4: placeholders differ")
    s = GOOD[lang]["a1"].replace("<1>", "</1><1>", 1)
    assert has(errors(lang, out_of(lang, a1=s)), "a1:")


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_missing_extra_duplicate_ids(lang):
    assert has(errors(lang, out_of(lang, a2=None)), "a2: missing")
    o = out_of(lang)
    o["units"].append({"id": "zz", "text": "x"})
    assert has(errors(lang, o), "zz: id is not in the batch")
    o = out_of(lang)
    o["units"].append(dict(o["units"][0]))
    assert has(errors(lang, o), "appears twice")


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_source_language_left(lang):
    e = errors(lang, out_of(lang, a1=ENGLISH.replace("The movement", "The <1>movement</1>")))
    assert has(e, "a1:") and (has(e, "untranslated") or has(e, "no Chinese") or has(e, "English"))


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_identical_to_source_rejected(lang):
    assert has(errors(lang, out_of(lang, a2=dict(SRC)["a2"])), "a2:")


@pytest.mark.parametrize("lang", ["es", "zh"])
def test_absurd_length_ratio(lang):
    e = errors(lang, out_of(lang, a2="Sí." if lang == "es" else "是。"))
    assert has(e, "a2: length ratio")
    long = GOOD[lang]["a2"] * 12
    assert has(errors(lang, out_of(lang, a2=long)), "length ratio")


def test_batch_level_ratio():
    # every unit plausible alone (0.55-0.6 is inside the slack) but the batch is far too short for Spanish
    short = {"a1": "El <1>altruismo eficaz</1> pregunta cómo usar nuestros recursos para ayudar.",
             "a2": "El riesgo existencial es la posibilidad de que se destruya el futuro humano.",
             "a3": "Consulte <1/> para saber más sobre la evidencia y los costos de este programa."}
    e = errors("es", out_of("es", **short))
    assert has(e, "batch length ratio")


def test_glossary_catches_wrong_rendering():
    es = [("effective altruism", ["altruismo eficaz", "altruismo efectivo"])]
    assert qa.check_batch(BATCH, out_of("es"), "es", es).ok
    wrong = GOOD["es"]["a1"].replace("altruismo eficaz", "altruismo eficiente")
    assert has(errors("es", out_of("es", a1=wrong), es), "glossary term 'effective altruism'")
    zh = [("existential risk", ["生存风险", "存在性风险"])]
    assert qa.check_batch(BATCH, out_of("zh"), "zh", zh).ok
    assert has(errors("zh", out_of("zh", a2=GOOD["zh"]["a2"].replace("生存风险", "存活危机")), zh), "glossary term")


def test_glossary_file(tmp_path):
    p = tmp_path / "g.tsv"
    p.write_text("# comment\neffective altruism\taltruismo eficaz|altruismo efectivo\tnote\n", encoding="utf-8")
    g = qa.load_glossary(p)
    assert g == [("effective altruism", ["altruismo eficaz", "altruismo efectivo"])]
    assert qa.load_glossary(tmp_path / "none.tsv") == []


def test_zh_full_width_punctuation_and_stray_english():
    half = GOOD["zh"]["a2"].replace("，", ",").replace("。", ".")
    e = errors("zh", out_of("zh", a2=half))
    assert has(e, "half-width")
    stray = GOOD["zh"]["a2"] + " this part was left in English by the model"
    assert has(errors("zh", out_of("zh", a2=stray)), "stray English")
    ok_names = GOOD["zh"]["a2"].replace("人类", "人类（Toby Ord）")
    assert not has(errors("zh", out_of("zh", a2=ok_names)), "a2: stray")      # short English in brackets is fine


def test_stray_angle_bracket_and_empty_and_wrong_type():
    assert has(errors("es", out_of("es", a4="Capítulo <dos")), "stray '<'")
    assert has(errors("es", out_of("es", a4="  ")), "empty translation")
    o = out_of("es")
    o["units"][3]["text"] = 5
    assert has(errors("es", o), "not a string")
    assert has(errors("es", {"nope": 1}), "a1: missing from the output")


def test_control_characters_not_in_source_rejected():
    mangled = GOOD["es"]["a2"].replace("a", "\x10", 1)
    assert has(errors("es", out_of("es", a2=mangled)), "control characters")
    assert not has(errors("es", out_of("es")), "control characters")


def test_entities_and_foreign_script_not_in_source_rejected():
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Qu&eacute; bien.")), "HTML entities")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Aun كده.")), "another script")
    assert not has(errors("es", out_of("es")), "HTML entities")
    assert not has(errors("es", out_of("es")), "another script")


def test_accept_ids_skips_english_check():
    ref = {"units": [{"id": "r1", "text": "MacAskill, W. (2015). Doing Good Better: How Effective Altruism Can Help You Make a Difference."}]}
    out = {"units": [{"id": "r1", "text": "MacAskill, W. (2015). Doing Good Better: How Effective Altruism Can Help You Make a Difference."}]}
    assert qa.check_batch(ref, out, "es").errors
    assert qa.check_batch(ref, out, "es", accept_ids=["r1"]).ok


def test_batch_not_mutated():
    snapshot = copy.deepcopy(BATCH)
    qa.check_batch(BATCH, out_of("es"), "es")
    assert BATCH == snapshot


def test_zh_glossary_file_is_well_formed():
    from pathlib import Path
    seen = {}
    for n, line in enumerate((Path(__file__).resolve().parent.parent / "glossary.zh.tsv").read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        assert len(cols) >= 2 and cols[0].strip() and cols[1].strip(), f"line {n}"
        assert cols[0].lower() not in seen, f"duplicate term {cols[0]} (line {n})"
        seen[cols[0].lower()] = n
        assert all(r.strip() for r in cols[1].split("|")), f"empty alternative, line {n}"
    gl = qa.load_glossary(Path(__file__).resolve().parent.parent / "glossary.zh.tsv")
    assert len(gl) >= 80


def test_kept_name_hides_shorter_glossary_term():
    gl = [("philanthropy", ["filantropía"]), ("Open Philanthropy", ["Open Philanthropy"])]
    batch = {"units": [{"id": "a", "text": "A report by Open Philanthropy staff on economic growth and its long history."}]}
    out = {"units": [{"id": "a", "text": "Un informe del equipo de Open Philanthropy sobre el crecimiento económico y su larga historia."}]}
    res = qa.check_batch(batch, out, "es", glossary=gl)
    assert not [e for e in res.errors if "glossary" in e]
    out2 = {"units": [{"id": "a", "text": "Un informe del equipo de Open Filantropía sobre el crecimiento económico y su larga historia."}]}
    assert [e for e in qa.check_batch(batch, out2, "es", glossary=gl).errors if "glossary" in e]


def test_kept_name_is_not_english_left_behind():
    gl = [("Giving What We Can", ["Giving What We Can"])]
    batch = {"units": [{"id": "a", "text": "Donate to Giving What We Can"}]}
    out = {"units": [{"id": "a", "text": "Donar a Giving What We Can"}]}
    assert not qa.check_batch(batch, out, "es", glossary=gl).errors
    batch2 = {"units": [{"id": "a", "text": "Please donate to Giving What We Can today"}]}
    assert qa.check_batch(batch2, batch2, "es", glossary=gl).errors


def test_glossary_term_inside_url_is_ignored():
    gl = [("philanthropy", ["filantropía"])]
    batch = {"units": [{"id": "a", "text": "https://blogs.kent.ac.uk/philanthropy/"}]}
    out = {"units": [{"id": "a", "text": "https://blogs.kent.ac.uk/philanthropy/"}]}
    assert not [e for e in qa.check_batch(batch, out, "es", glossary=gl).errors if "glossary" in e]


def test_layout_whitespace_does_not_count_toward_length():
    src = "<1>\n    \n      By\n      <2>\n        \n          <3>Kelsey Piper</3>\n        \n      </2>\n  Oct 29, 2019,  8:00am EDT\n    \n  </1>"
    out = "<1>Por <2><3>Kelsey Piper</3></2> 29 oct 2019, 8:00 a. m. EDT</1>"
    r = qa._vlen(out, "es") / qa._vlen(src, "es")
    assert 0.9 <= r <= 1.5


def test_pdf_broken_url_does_not_count_toward_length():
    src = "Smith, J. (2020). Report. https:/ /doi.org/10.1234/abcd.efgh.2020.123456"
    out = "Smith, J. (2020). Informe. https://doi.org/10.1234/abcd.efgh.2020.123456"
    r = qa._vlen(out, "es") / qa._vlen(src, "es")
    assert 0.9 <= r <= 1.5


def test_letter_spaced_source_length():
    # PDF exports that space every letter must not make a faithful translation fail the length ratio
    src = "T h e  t o t a l  n u m b e r  o f  p e o p l e  w h o  h a v e  e v e r  l i v e d ,  a c r o s s  t h e  e n t i r e  h u m a n  p a s t ."
    assert qa.unspace(src) == "The total number of people who have ever lived, across the entire human past."
    assert qa.unspace("The total number of people") == "The total number of people"
    batch = {"units": [{"id": "s1", "text": src}]}
    out = {"s1": "El número total de personas que han vivido alguna vez, a lo largo de todo el pasado humano."}
    assert qa.check_batch(batch, out, "es").ok


def test_mangled_accent_escapes_rejected():
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Un mill%%%n.")), "mangled letters")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " La reducci%%n.")), "mangled letters")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " La interacci33n.")), "mangled into")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " La aproximaci%23n.")), "mangled letters")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Un mill%00f3n.")), "mangled letters")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Es b%asicamente as%i.")), "mangled letters")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Un hombre, %verdad?")), "mangled letters")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " La poblaci%#243;n.")), "mangled letters")
    assert not has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Subió un 20% anual.")), "mangled letters")
    assert not has(errors("es", out_of("es")), "mangled letters")


def test_digit_accent_leaks_rejected():
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " La investigaci3n es m3s.")), "mangled into '3'")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " La investigaciu00f3n.")), "mangled into '3'")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Le gustar1a una cirug1a.")), "mangled into '3'")
    assert has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " 3/Cu3/nto se evit3/?")), "mangled into '3'")
    assert not has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " El virus H3N2 y mp3.")), "mangled into '3'")
    assert not has(errors("es", out_of("es", a2=GOOD["es"]["a2"] + " Una dosis de 3/4 y la ruta /v3/api.")), "mangled into '3'")
    assert not has(errors("es", out_of("es")), "mangled into '3'")
