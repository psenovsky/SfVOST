# -*- coding: utf-8 -*-
"""Test Planu 3: v retry smyčce _analizovat_llm chybí break po úspěchu.

Ověřuje, že:
  1. úspěšná analýza = přesně 1 HTTP volání na endpoint (ne MAX_LLM_RETRY),
  2. trvalý pád endpointu = nejvýše MAX_LLM_RETRY volání,
  3. pád a pak úspěch = 2 volání a výsledkem je ta úspěšná odpověď,
  4. odpověď bez použitelného obsahu (prázdné pole []) se opakuje jako neúspěch.
"""
import io
import json
import urllib.request
from contextlib import redirect_stdout

from src.newton_one import llm_analyzer
from src.newton_one.models import MAX_LLM_RETRY

PLATNA_KONFIGURACE = {
    "valid": True,
    "host": "localhost",
    "port": 8000,
    "model": "test-model",
    "temperature": 0.0,
    "max_tokens": 512,
    "timeout": 1,
    "health_check_timeout": 1,
}

ANALYZA = [{
    "ner": {"PER": ["Petr Pavel"], "ORG": [], "LOC": [], "GPE": ["Praha"],
            "DATE": [], "FAC": []},
    "sentiment": "negativní",
    "dezinformace": "ne",
    "klíčová slova": ["tornádo"],
}]


class FakeResponse:
    """Náhrada odpovědi endpointu (context manager jako urlopen)."""

    def __init__(self, obsah):
        self._b = obsah.encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def obal_obsahu(vysledek):
    """Obalí výsledek analýzy do OpenAI kompatibilní odpovědi."""
    return json.dumps({"choices": [{"message": {"content": json.dumps(vysledek)}}]})


def spust(chovani):
    """Nahradí urlopen a _check_llm_config; vrátí (výsledek, počet volání, stdout)."""
    puvodni_urlopen = urllib.request.urlopen
    puvodni_konfigurace = llm_analyzer._check_llm_config
    stav = {"pocet": 0}

    def fake_urlopen(*a, **k):
        stav["pocet"] += 1
        return chovani(stav["pocet"])

    urllib.request.urlopen = fake_urlopen
    llm_analyzer._check_llm_config = lambda: dict(PLATNA_KONFIGURACE)
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            v = llm_analyzer._analizovat_llm("Příspěvek o tornádu v Praze.", "CZ")
        return v, stav["pocet"], buf.getvalue()
    finally:
        urllib.request.urlopen = puvodni_urlopen
        llm_analyzer._check_llm_config = puvodni_konfigurace


def test_uspech_jednim_volanim():
    """Úspěch musí ukončit smyčku ihned – jen jedno volání na endpoint."""
    v, pocet, _ = spust(lambda n: FakeResponse(obal_obsahu(ANALYZA)))
    assert pocet == 1, f"Úspěšná analýza musí volat endpoint jen jednou (got {pocet})"
    assert v["ok"] is True and v["sentiment"] == "negativní"
    assert v["ner"]["PER"] == ["Petr Pavel"], "Výsledek úspěšné analýzy se nesmí zahodit"
    print(f"  ✅ úspěch → {pocet} volání (před fixem {MAX_LLM_RETRY})")


def test_selhani_vycerpa_pokusy():
    """Trvalé selhání = nejvýše MAX_LLM_RETRY volání, ok=False."""
    def padajici(n):
        raise TimeoutError("timed out")

    v, pocet, vystup = spust(padajici)
    assert pocet == MAX_LLM_RETRY, f"Má být nejvýše {MAX_LLM_RETRY} pokusů (got {pocet})"
    assert v["ok"] is False and v["sentiment"] == ""
    assert vystup.count("endpoint neodpověděl nebo selhal") == MAX_LLM_RETRY, \
        "Každý neúspěšný pokus má být ohlášen"
    print(f"  ✅ trvalé selhání → {pocet} pokusů, ok=False")


def test_selhani_nasledovane_uspechem():
    """První pokus spadne, druhý uspěje → 2 volání a platný výsledek."""
    def jednou_padejici(n):
        if n == 1:
            raise TimeoutError("timed out")
        return FakeResponse(obal_obsahu(ANALYZA))

    v, pocet, _ = spust(jednou_padejici)
    assert pocet == 2, f"Po selhání a úspěchu mají být 2 volání (got {pocet})"
    assert v["ok"] is True and v["sentiment"] == "negativní", "Úspěšná odpověď musí přebít selhání"
    print("  ✅ selhání pak úspěch → 2 volání, výsledek z úspěšného pokusu")


def test_prazdna_odpoved_je_neuspech():
    """Odpověď bez obsahu (prázdné pole) se má opakovat, ale ne donekonečna."""
    v, pocet, _ = spust(lambda n: FakeResponse(obal_obsahu([])))
    assert pocet == MAX_LLM_RETRY, f"Prázdná odpověď = neúspěch, {MAX_LLM_RETRY} pokusů (got {pocet})"
    assert v["ok"] is False, "Prázdné pole od LLM musí být ok=False"
    print(f"  ✅ prázdné pole [] → {pocet} pokusů, ok=False")
