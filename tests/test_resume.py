# -*- coding: utf-8 -*-
"""Test: průběžné ukládání + navázání (resume) v newton_one.py.

Simuluje přerušení běhu (výpadek proudu / crash) uprostřed zpracování a ověří,
že při dalším spuštění se již hotové záznamy přeskočí a dopíší se jen zbývající.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import newton_one as nn


def make_input(path):
    """Vytvoří JSONL vstup s 3 záznamy (A, B, C)."""
    radky = [
        {"Kód článku": "A", "Plné znění": "První příspěvek o tornádě.", "Země": "CZ"},
        {"Kód článku": "B", "Plné znění": "Druhý příspěvek o povodni.", "Země": "CZ"},
        {"Kód článku": "C", "Plné znění": "Třetí příspěvek o zemětřesení.", "Země": "CZ"},
    ]
    with open(path, "w", encoding="utf-8") as f:
        for r in radky:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def run_once(crash_on=None):
    """Spustí main() s monkeypatchovaným LLM. Vrať (volání, výjimka)."""
    volani = {"count": 0}

    def fake_llm(text, zeme=""):
        volani["count"] += 1
        if crash_on is not None and text.startswith(crash_on):
            raise RuntimeError("SIMULOVANÝ CRASH (výpadek proudu)")
        # Úspěšná analýza musí mít vyplněné sentiment_LLM, jinak se záznam při
        # navázání považuje za selhaný a zpracuje se znovu (Plan 2).
        return {
            "ner": {"PER": ["Praha"], "ORG": [], "LOC": [], "GPE": [], "DATE": [], "FAC": []},
            "sentiment": "neutrální",
            "dezinformace": "ne",
            "klíčová slova": ["krizové situace"],
            "ok": True,
        }

    nn._analizovat_ner_llm = fake_llm
    nn._ověřit_endpoint = lambda: (True, None)
    try:
        nn.main()
        return volani["count"], None
    except Exception as exc:  # noqa: BLE001
        return volani["count"], exc


def nacti_kody(out):
    with open(out, encoding="utf-8") as f:
        return sorted(json.loads(radek).get("Kód článku") for radek in f if radek.strip())


def test_prubezne_ukladani_a_navazani(tmp):
    inp = os.path.join(tmp, "input.jsonl")
    out = os.path.join(tmp, "vysledek.jsonl")
    make_input(inp)
    sys.argv = ["newton_one.py", "-c", inp, "-o", out]

    # 1. spuštění: simulujeme crash při zpracování záznamu C
    volani_1, exc = run_once(crash_on="Třetí")
    assert exc is not None, "Očekávali jsme simulovaný crash"
    # volání se inkrementuje PŘED vyhozením výjimky → C je také spočítáno
    assert volani_1 == 3, f"A a B by měly být zpracovány (got {volani_1})"
    assert nacti_kody(out) == ["A", "B"], "A a B by měly být uloženy průběžně"

    # 2. navázání: stejné spuštění, A a B se přeskočí, zpracuje se jen C
    volani_2, exc = run_once(crash_on=None)
    assert exc is None, f"Druhé spuštění nemělo selhat ({exc})"
    assert volani_2 == 1, f"Při navázání by měl být analyzován jen záznam C (got {volani_2})"
    assert nacti_kody(out) == ["A", "B", "C"], "Výstup by měl obsahovat všech 3"

    # 3. idempotence: třetí spuštění vše přeskočí, nic se nepřečte z LLM
    volani_3, exc = run_once(crash_on=None)
    assert exc is None and volani_3 == 0, f"Třetí běh by měl přeskočit vše (got {volani_3})"
    assert len(nacti_kody(out)) == 3, "Po navázání nemělo vzniknout duplicity"
