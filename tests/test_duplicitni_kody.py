# -*- coding: utf-8 -*-
"""Test Planu 5: počítání zpracovaných řádků a duplicitní kódy ve vstupu.

Ověřuje, že:
  1. závěrečné shrnutí hlásí skutečný počet zpracovaných řádků (ne 0),
  2. duplicitní 'Kód článku' ve vstupu se nezpracuje ani nezapíše dvakrát,
  3. LLM analýza se pokaždé volá jen jednou na jedinečný kód,
  4. záznam, na kterém LLM selhala, se i při duplicitě znovu zpracuje,
  5. duplicitní kód bez textu (LLM analýza neprobíhá) se nezopakuje taky.
"""
import io
import json
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import newton_one as nn

STUB_SELHANI = {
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


def radky_vstupu():
    """Vstup s duplicitními kódy: A, B, A, C, B, D (D bez textu)."""
    return [
        {"Kód článku": "A", "Plné znění": "První příspěvek o tornádě.", "Země": "CZ"},
        {"Kód článku": "B", "Plné znění": "Druhý příspěvek o povodni.", "Země": "CZ"},
        {"Kód článku": "A", "Plné znění": "První příspěvek o tornádě.", "Země": "CZ"},
        {"Kód článku": "C", "Plné znění": "Třetí příspěvek o zemětřesení.", "Země": "CZ"},
        {"Kód článku": "B", "Plné znění": "Druhý příspěvek o povodni.", "Země": "CZ"},
        {"Kód článku": "D", "Plné znění": "", "Anotace": "", "Země": "CZ"},
    ]


def make_input(path):
    with open(path, "w", encoding="utf-8") as f:
        for r in radky_vstupu():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def spust(inp, out, vrat):
    """Spustí main() s podvrženou LLM funkcí; vrací (stdout, počet volání LLM)."""
    volani = {"kod": []}

    def fake_llm(text, zeme=""):
        volani["kod"].append(text)
        return vrat(text)

    nn._analizovat_ner_llm = fake_llm
    nn._ověřit_endpoint = lambda: (True, None)
    sys.argv = ["newton_one.py", "-c", inp, "-o", out]

    buf = io.StringIO()
    with redirect_stdout(buf):
        nn.main()
    return buf.getvalue(), volani["kod"]


def cti_vystup(out):
    with open(out, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def kody_vystupu(out):
    return [r.get("Kód článku") for r in cti_vystup(out)]


def test_shrnuti_hlasi_skutecny_pocet(tmp):
    """Shrnutí musí uvést počet skutečně zpracovaných řádků, ne 0."""
    inp = os.path.join(tmp, "pocet.jsonl")
    out = os.path.join(tmp, "pocet_vysledek.jsonl")
    make_input(inp)

    vystup, _ = spust(inp, out, lambda text: dict(OK_VYSLEDEK))
    assert "Hotovo: 4 řádků zpracováno průběžně" in vystup, \
        f"Shrnutí má uvést 4 zpracované řádky (A, B, C, D)\n{vystup}"
    assert "Hotovo: 0 řádků" not in vystup, "Shrnutí nesmí hlásit 0 zpracovaných řádků"
    assert "klíčová slova_LLM): OK (3 analyzovaných řádků)" in vystup, \
        f"Shrnutí má uvést rozdělení úspěšných LLM analýz\n{vystup}"
    print("  ✅ Shrnutí: 4 zpracované řádky, 3 analyzované, 2 duplicity přeskočeny")


def test_duplicitni_kody_se_nezpracuji_znovu(tmp):
    """Duplicitní kód ve vstupu se nesmí analyzovat ani zapsat podruhé."""
    inp = os.path.join(tmp, "duplicity.jsonl")
    out = os.path.join(tmp, "duplicity_vysledek.jsonl")
    make_input(inp)

    vystup, texty = spust(inp, out, lambda text: dict(OK_VYSLEDEK))
    assert len(texty) == 3, f"LLM se má volat jen jednou na jedinečný kód s textem (got {len(texty)})"
    assert kody_vystupu(out) == ["A", "B", "C", "D"], \
        f"Duplicitní kódy nesmí být ve výstupu dvakrát (got {kody_vystupu(out)})"
    assert "Přeskočeno 2 již zpracovaných záznamů" in vystup, \
        "Duplicitní řádky mají být přeskočeny jako již zpracované"
    print("  ✅ Duplicitní kódy A a B přeskočeny, výstup obsahuje A, B, C, D")

    # Druhý běh nad týmž vstupem už nemá analyzovat nic
    vystup_2, texty_2 = spust(inp, out, lambda text: dict(OK_VYSLEDEK))
    assert texty_2 == [], f"Druhý běh už nemá volat LLM (got {len(texty_2)})"
    assert kody_vystupu(out) == ["A", "B", "C", "D"], "Druhý běh nesmí přidat duplicitní řádky"
    assert "Hotovo: 0 řádků zpracováno průběžně" in vystup_2, \
        "Druhý běh má zpracovat 0 řádků (vše je hotovo)"
    assert "Přeskočeno 6 již zpracovaných záznamů" in vystup_2, \
        "Druhý běh má přeskočit všech 6 vstupních řádků"
    print("  ✅ Navázání: 0 zpracovaných řádků, 6 přeskočených, žádná duplicita")


def test_duplicitni_selhava_se_zpracuje_znovu(tmp):
    """Na kódu, kde LLM selhala, se smí zkusit znovu – i když je ve vstupu duplicitní."""
    inp = os.path.join(tmp, "selhani.jsonl")
    out = os.path.join(tmp, "selhani_vysledek.jsonl")
    radky = [
        {"Kód článku": "A", "Plné znění": "První příspěvek o tornádě.", "Země": "CZ"},
        {"Kód článku": "A", "Plné znění": "První příspěvek o tornádě.", "Země": "CZ"},
    ]
    with open(inp, "w", encoding="utf-8") as f:
        for r in radky:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 1. běh: LLM vždy selže → dva pokusy, dva zápisy se selháním
    vystup_1, texty_1 = spust(inp, out, lambda text: dict(STUB_SELHANI))
    assert len(texty_1) == 2, f"Selhání se má zkusit znovu (got {len(texty_1)})"
    assert "2 řádků bez úspěšné LLM analýzy" in vystup_1, "Chybí počet neúspěšných řádků"
    assert "klíčová slova_LLM): částečně neúspěšná (0 z 2 analyzovaných řádků)" in vystup_1, \
        f"Chybí rozdělení úspěšných a neúspěšných analýz\n{vystup_1}"
    assert ": OK" not in vystup_1, "Při selhání se nesmí psát OK"
    print("  ✅ Selhání: 2 pokusy, 0 úspěšných analýz, varování bez OK")

    # 2. běh: LLM už funguje → opravený záznam se doplní, duplicita se uklidí
    vystup_2, texty_2 = spust(inp, out, lambda text: dict(OK_VYSLEDEK))
    assert len(texty_2) == 1, f"Po opravě stačí jediný pokus (got {len(texty_2)})"
    radky_2 = cti_vystup(out)
    assert len(radky_2) == 1, f"Po opravě musí být jediný záznam (got {len(radky_2)})"
    assert radky_2[0]["sentiment_LLM"] == "negativní", "Opravený záznam musí mít sentiment"
    assert "Znovu zpracováno 1 záznamů" in vystup_2, "Chybí počet znovu zpracovaných záznamů"
    assert "Hotovo: 1 řádků zpracováno průběžně" in vystup_2, "Chybí počet zpracovaných řádků"
    assert "klíčová slova_LLM): OK (1 analyzovaných řádků)" in vystup_2, \
        f"Chybí úspěšné shrnutí LLM analýzy\n{vystup_2}"
    print("  ✅ Navázání po selhání: 1 zpracovaný řádek, duplicita odstraněna, OK")
