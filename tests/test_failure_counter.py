# -*- coding: utf-8 -*-
"""Test Planu 1: počítání řádků bez úspěšné LLM analýzy (newton_one.py).

Ověřuje, že:
  1. _analizovat_llm vrací příznak 'ok' (False při chybě, True při reálné odpovědi),
  2. hlavní smyčka počítá neúspěšné řádky i tehdy, když stub vrací neprázdné 'ner',
  3. závěrečné shrnutí nikdy nepíše "OK", pokud byly započteny neúspěchy.
"""
import io
import json
import os
import sys
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import newton_one as nn
from src.newton_one import llm_analyzer

# Stub, který vrací NEPRÁZDNÝ dict v 'ner' – přesně situace popsaná v Planu 1
STUB_S_NEPRAZDNYM_NER = {
    "ner": {"PER": [], "ORG": [], "LOC": [], "GPE": [], "DATE": [], "FAC": []},
    "sentiment": "",
    "dezinformace": "",
    "klíčová slova": [],
    "ok": False,
}

OK_VYSLEDEK = {
    "ner": {"PER": ["Petr Pavel"], "ORG": [], "LOC": [], "GPE": ["Praha"],
            "DATE": [], "FAC": []},
    "sentiment": "negativní",
    "dezinformace": "ne",
    "klíčová slova": ["tornádo"],
    "ok": True,
}


def make_input(path, pocet=3):
    """Vytvoří JSONL vstup s daným počtem záznamů."""
    with open(path, "w", encoding="utf-8") as f:
        for i in range(1, pocet + 1):
            f.write(json.dumps({
                "Kód článku": chr(64 + i),
                "Plné znění": f"Příspěvek číslo {i} o povodni.",
                "Země": "CZ",
            }, ensure_ascii=False) + "\n")


def spust_s_fake_llm(vrat, tmp, pocet=3):
    """Spustí main() s podvrženou LLM funkcí; vrací (stdout, kod_naslosti)."""
    inp = os.path.join(tmp, "input.jsonl")
    out = os.path.join(tmp, "vysledek.jsonl")
    make_input(inp, pocet)
    if os.path.exists(out):
        os.remove(out)

    nn._analizovat_ner_llm = lambda text, zeme="": vrat(text)
    nn._ověřit_endpoint = lambda: (True, None)
    sys.argv = ["newton_one.py", "-c", inp, "-o", out]

    buf = io.StringIO()
    with redirect_stdout(buf):
        nn.main()
    return buf.getvalue()


def test_priznak_ok_v_analyzatoru():
    """_analizovat_llm musí vracet ok=False při chybě a ok=True při úspěchu."""
    puvodni = urllib.request.urlopen

    class FakeResponse:
        def __init__(self, obsah):
            self._b = obsah.encode("utf-8")

        def read(self):
            return self._b

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    # (a) endpoint selhává (timeout) → ok=False
    def timeout(*a, **k):
        raise TimeoutError("timed out")

    urllib.request.urlopen = timeout
    v = llm_analyzer._analizovat_llm("Nějaký text o krizi.", "CZ")
    assert v.get("ok") is False, f"Při chybě endpointu musí být ok=False (got {v.get('ok')!r})"
    assert v["sentiment"] == "", "Při chybě musí být sentiment prázdný"

    # (b) endpoint vrátí prázdné pole [] → ok=False
    prazdne = json.dumps({"choices": [{"message": {"content": "[]"}}]})
    urllib.request.urlopen = lambda *a, **k: FakeResponse(prazdne)
    v = llm_analyzer._analizovat_llm("Nějaký text o krizi.", "CZ")
    assert v.get("ok") is False, f"Prázdné pole od LLM musí být ok=False (got {v.get('ok')!r})"

    # (c) endpoint vrátí platnou analýzu → ok=True
    odpoved = [{
        "ner": {"PER": ["Petr Pavel"], "ORG": [], "LOC": [], "GPE": ["Praha"],
                "DATE": [], "FAC": []},
        "sentiment": "negativní",
        "dezinformace": "ne",
        "klíčová slova": ["tornádo"],
    }]
    obsah = json.dumps({"choices": [{"message": {"content": json.dumps(odpoved)}}]})
    urllib.request.urlopen = lambda *a, **k: FakeResponse(obsah)
    v = llm_analyzer._analizovat_llm("Nějaký text o krizi.", "CZ")
    assert v.get("ok") is True, f"Úspěšná analýza musí být ok=True (got {v.get('ok')!r})"
    assert v["sentiment"] == "negativní" and v["ner"]["PER"] == ["Petr Pavel"]

    urllib.request.urlopen = puvodni
    print("  ✅ příznak 'ok' v _analizovat_llm funguje (chyba / prázdno / úspěch)")


def test_shrnuti_pri_vysilnych_odpovedich(tmp):
    """Všechny řádky selhaly → shrnutí nesmí tvrdit OK, musí vypsat počet."""
    vystup = spust_s_fake_llm(lambda text: dict(STUB_S_NEPRAZDNYM_NER), tmp)
    assert ": OK" not in vystup, "Shrnutí nesmí psát OK, pokud všechny řádky selhaly"
    assert "částečně neúspěšná" in vystup, "Chybí informace o neúspěšné LLM analýze"
    assert "3 řádků bez úspěšné LLM analýzy" in vystup, "Nebyl vypočten počet neúspěšných řádků"
    print("  ✅ 3/3 selhaných řádků → '3 řádků bez úspěšné LLM analýzy', žádné OK")


def test_shrnuti_pri_castecnem_selhani(tmp):
    """Jeden řádek selhal → počet 1, žádné OK."""
    def selhava_u_prvniho(text):
        if text.startswith("Příspěvek číslo 1"):
            return dict(STUB_S_NEPRAZDNYM_NER)
        return dict(OK_VYSLEDEK)

    vystup = spust_s_fake_llm(selhava_u_prvniho, tmp)
    assert ": OK" not in vystup, "Shrnutí nesmí psát OK při částečném selhání"
    assert "1 řádků bez úspěšné LLM analýzy" in vystup, "Počet neúspěšných řádků není 1"
    print("  ✅ 1/3 selhaných řádků → '1 řádků bez úspěšné LLM analýzy', žádné OK")


def test_shrnuti_pri_plnem_uspechu(tmp):
    """Všechny řádky prošly → OK a žádná varování."""
    vystup = spust_s_fake_llm(lambda text: dict(OK_VYSLEDEK), tmp)
    assert "klíčová slova_LLM): OK" in vystup, "Při plném úspěchu musí být vypisováno OK"
    assert "bez úspěšné LLM analýzy" not in vystup, "Při plném úspěchu nesmí být varování"
    print("  ✅ 0 selhaných řádků → 'LLM analýza ...: OK' bez varování")
