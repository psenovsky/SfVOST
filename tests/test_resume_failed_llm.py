# -*- coding: utf-8 -*-
"""Test Planu 2: navázání nesmí přeskočit záznamy, na kterých selhala LLM analýza.

Ověřuje, že:
  1. záznamy uložené s prázdnou LLM analýzou se při dalším běhu znovu zpracují,
  2. při tom nevzniknou duplicity (výstup se automaticky opraví),
  3. záznamy bez textu zůstávají zachované a znovu se nezpracovávají,
  4. režim --opravit vyčistí již znečištěný výstup i duplicity a vytvoří zálohu.
"""
import io
import json
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import newton_one as nn
from src.newton_one import data_io

# Stub odpovídající selhání endpointu (Plan 1) – neprázdný 'ner', ale ok=False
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


def make_input(path):
    """Vstup se 3 záznamy s textem a 1 záznamem bez textu (jen anotace chybí)."""
    radky = [
        {"Kód článku": "A", "Plné znění": "První příspěvek o tornádě.", "Země": "CZ"},
        {"Kód článku": "B", "Plné znění": "Druhý příspěvek o povodni.", "Země": "CZ"},
        {"Kód článku": "C", "Anotace": "Třetí příspěvek o zemětřesení.", "Země": "CZ"},
        {"Kód článku": "D", "Plné znění": "", "Anotace": "", "Země": "CZ"},
    ]
    with open(path, "w", encoding="utf-8") as f:
        for r in radky:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def spust(inp, out, vrat, extra_argv=()):
    """Spustí main() s podvrženou LLM funkcí; vrací (stdout, počet volání LLM)."""
    volani = {"count": 0}

    def fake_llm(text, zeme=""):
        volani["count"] += 1
        return vrat(text)

    nn._analizovat_ner_llm = fake_llm
    nn._ověřit_endpoint = lambda: (True, None)
    sys.argv = ["newton_one.py", "-c", inp, "-o", out, *extra_argv]

    buf = io.StringIO()
    with redirect_stdout(buf):
        nn.main()
    return buf.getvalue(), volani["count"]


def cti_vystup(out):
    """Načte výstupní JSONL jako seznam objektů."""
    with open(out, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def stav_llm(radky):
    """(kód -> sentiment_LLM) pro každý záznam."""
    return {r.get("Kód článku"): r.get("sentiment_LLM") for r in radky}


def test_selhane_zaznamy_se_zpracuji_znovu(tmp):
    """LLM selhala → další běh s funkčním LLM doplní data, bez duplicit."""
    inp = os.path.join(tmp, "input.jsonl")
    out = os.path.join(tmp, "vysledek.jsonl")
    make_input(inp)

    # 1. běh: endpoint odpovídá chybou → všechny záznamy s textem zůstanou prázdné
    vystup_1, volani_1 = spust(inp, out, lambda text: dict(STUB_SELHANI))
    radky_1 = cti_vystup(out)
    assert volani_1 == 3, f"LLM se má volat jen pro záznamy s textem (got {volani_1})"
    assert stav_llm(radky_1) == {"A": "", "B": "", "C": "", "D": None}, \
        f"Po selhání mají být LLM pole prázdná (got {stav_llm(radky_1)})"
    assert "3 řádků bez úspěšné LLM analýzy" in vystup_1, \
        "Shrnutí má hlásit počet záznamů bez úspěšné LLM analýzy"
    print("  ✅ 1. běh: 3 selhané záznamy uloženy s prázdnou LLM analýzou")

    # 2. běh: LLM funguje → selhané záznamy se musí znovu zpracovat
    vystup_2, volani_2 = spust(inp, out, lambda text: dict(OK_VYSLEDEK))
    radky_2 = cti_vystup(out)
    assert volani_2 == 3, f"Při navázání se musí znovu analyzovat A, B a C (got {volani_2})"
    assert len(radky_2) == 4, f"Po opravě musí být ve výstupu 4 záznamy (got {len(radky_2)})"
    kody = [r.get("Kód článku") for r in radky_2]
    assert sorted(kody) == ["A", "B", "C", "D"], f"Vznikly duplicity nebo chybí záznamy (got {kody})"
    assert stav_llm(radky_2) == {"A": "negativní", "B": "negativní", "C": "negativní", "D": None}, \
        f"LLM analýza chybí u znovu zpracovaných záznamů (got {stav_llm(radky_2)})"
    assert "Znovu zpracováno 3 záznamů" in vystup_2, "Shrnutí má uvést počet znovu zpracovaných záznamů"
    assert os.path.exists(out + ".bak"), "Při opravě výstupu musí vzniknout záloha .bak"
    print("  ✅ 2. běh: A, B, C znovu zpracovány, 4 záznamy bez duplicit, záloha .bak")

    # 3. běh: vše hotové → nic se nezpracovává, počet záznamů se nemění
    vystup_3, volani_3 = spust(inp, out, lambda text: dict(OK_VYSLEDEK))
    assert volani_3 == 0, f"Třetí běh už nemá volat LLM (got {volani_3})"
    assert len(cti_vystup(out)) == 4, "Třetí běh nesmí přidat žádné záznamy"
    assert "Přeskočeno 4 již zpracovaných záznamů" in vystup_3, "Všechny záznamy mají být přeskočeny"
    print("  ✅ 3. běh: vše přeskočeno, žádné duplicity")


def test_zaznam_bez_textu_se_nezpracovava_znovu(tmp):
    """Záznam bez textu se neanalyzuje, ale v opravě se nesmí zahodit."""
    inp = os.path.join(tmp, "input2.jsonl")
    out = os.path.join(tmp, "vysledek2.jsonl")
    make_input(inp)

    spust(inp, out, lambda text: dict(STUB_SELHANI))
    spust(inp, out, lambda text: dict(OK_VYSLEDEK))

    stav = data_io.precteni_stav_vystupu(out)
    assert "D" in stav["hotove_kody"], "Záznam bez textu musí být považován za hotový"
    assert "D" not in stav["chybi_llm_kody"], "Záznam bez textu se nesmí opakovat donekonečna"
    assert "D" in stav_llm(cti_vystup(out)), "Oprava nesmí zahodit záznam bez textu"
    print("  ✅ Záznam bez textu zůstává ve výstupu a už se znovu nezpracovává")


def test_oprava_prikazove_cesty(tmp):
    """Režim --opravit vyčistí ručně znečištěný výstup (prázdné LLM + duplicity)."""
    out = os.path.join(tmp, "znecistene.jsonl")
    radky = [
        {"Kód článku": "A", "Plné znění": "text", "sentiment_LLM": "pozitivní"},
        {"Kód článku": "B", "Plné znění": "text", "sentiment_LLM": ""},   # selhání
        {"Kód článku": "A", "Plné znění": "text", "sentiment_LLM": "pozitivní"},  # duplikát
        {"Kód článku": "C", "Plné znění": "text", "NER_LLM": {"PER": ["Praha"]}},  # bez sentimentu
        {"Kód článku": "D", "Plné znění": "", "sentiment_LLM": ""},       # bez textu
    ]
    with open(out, "w", encoding="utf-8") as f:
        for r in radky:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.write('{"Kód článku": "E", "Plné zně')  # trhaný řádek po přerušení

    stav = data_io.precteni_stav_vystupu(out)
    assert sorted(stav["chybi_llm_kody"]) == ["B", "C"], \
        f"Stav musí odhalit záznamy bez úspěšné LLM analýzy (got {stav})"
    assert stav["duplikaty"] == 1, f"Stav musí odhalit duplikát kódu A (got {stav})"
    assert stav["poskozeno"] == 1, f"Stav musí odhalit trhaný řádek (got {stav})"
    assert sorted(stav["hotove_kody"]) == ["A", "D"], f"Hotové jsou jen A a D (got {stav})"

    sys.argv = ["newton_one.py", "--opravit", "-o", out]
    buf = io.StringIO()
    with redirect_stdout(buf):
        nn.main()
    vystup = buf.getvalue()

    kody = [r.get("Kód článku") for r in cti_vystup(out)]
    assert kody == ["A", "D"], f"Výstup má obsahovat jen A a D (got {kody})"
    assert os.path.exists(out + ".bak"), "Režim --opravit musí vytvořit zálohu"
    assert "odstraněno 2 záznamů bez úspěšné LLM analýzy" in vystup, "Chybí souhrnutí opravy"
    assert "odstraněno 1 duplicitních záznamů" in vystup, "Chybí počet odstraněných duplicit"
    assert not os.path.exists(out + ".tmp"), "Dočasný soubor musí být odstraněn"
    print("  ✅ --opravit: odstraněny prázdné LLM záznamy, duplikát, nečitelný řádek; zachován A a D")

    # Druhý běh už soubor není potřeba přepisovat
    sys.argv = ["newton_one.py", "--opravit", "-o", out]
    buf = io.StringIO()
    with redirect_stdout(buf):
        nn.main()
    assert "je čistý" in buf.getvalue(), "Čistý výstup se má pouze ohlásit, ne přepisovat"
    print("  ✅ --opravit na čistém výstupu: bez zásahu, bez nové zálohy")

    # Chybějící výstupní soubor nesmí shodit běh
    sys.argv = ["newton_one.py", "--opravit", "-o", os.path.join(tmp, "neexistuje.jsonl")]
    buf = io.StringIO()
    with redirect_stdout(buf):
        nn.main()
    assert "neexistuje" in buf.getvalue(), "Chybějící soubor musí být ohlášen"
    print("  ✅ --opravit nad neexistujícím souborem: hlášena chyba, žádná páka")
