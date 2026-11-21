# -*- coding: utf-8 -*-
"""Test Planu 6: v newton_one.py nejsou mrtvé ani překryté definice LLM vrstvy.

Po reorganizaci do src/newton_one/ v modulu zůstaly pozůstatky, které python
ani lint neodhalí: mrtvý import, vlastní kopie _check_llm_config (s rozbitou
cestou k config.ini) a znovu definovaná konstanta MAX_LLM_RETRY.

Ověřuje, že:
  1. newton_one._check_llm_config je TAŽ funkce z config_loader (nic ji nepřekrývá),
  2. newton_one.MAX_LLM_RETRY je konstanta z models.py, ne vlastní kopie,
  3. _analizovat_llm si sahá na modulový _llm (v těle není druhý import),
  4. v source newton_one.py není definice _check_llm_config ani přiřazení
     MAX_LLM_RETRY / _llm_config_path (překrytí je neviditelné pro oko),
  5. cesta k config.ini ukazuje do kořene repozitáře, ne o úroveň výš.
"""
import ast
import os
import sys

KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOREN)

import newton_one as nn
from src.newton_one import config_loader, llm_analyzer, models

ZDROJAK = os.path.join(KOREN, "newton_one.py")


def strom():
    """Vrátí parsovaný strom zdrojáku newton_one.py."""
    with open(ZDROJAK, encoding="utf-8") as f:
        return ast.parse(f.read())


def importovane_aliasy(co_importovat):
    """Najde všechny aliasy importu daného symbolu ve zdrojácích (vrstně i uvnitř funkcí)."""
    aliasy = []
    for uzel in ast.walk(strom()):
        if isinstance(uzel, ast.ImportFrom) and uzel.module == co_importovat:
            for alias in uzel.names:
                aliasy.append((uzel.lineno, alias.name, alias.asname))
    return aliasy


def test_check_llm_config_je_kanonicky():
    """newton_one si nesmí definovat vlastní kopii _check_llm_config."""
    assert nn._check_llm_config is config_loader._check_llm_config, \
        "newton_one._check_llm_config není funkce z config_loader – je překryta vlastní kopií"
    assert nn._check_llm_config is llm_analyzer._check_llm_config, \
        "LLM analyzátor a newton_one používají různé _check_llm_config"
    definice = [n for n in ast.walk(strom())
                if isinstance(n, ast.FunctionDef) and n.name == "_check_llm_config"]
    assert not definice, \
        f"newton_one.py stále definuje vlastní _check_llm_config na řádku(s) {[d.lineno for d in definice]}"
    print("  ✅ _check_llm_config je jediná funkce z config_loader, žádná kopie v newton_one.py")


def test_max_llm_retry_se_neprepisuje():
    """MAX_LLM_RETRY musí pocházet z models.py, ne být znovudefinovaná konstanta."""
    assert nn.MAX_LLM_RETRY == models.MAX_LLM_RETRY, \
        f"MAX_LLM_RETRY ({nn.MAX_LLM_RETRY}) se liší od models.py ({models.MAX_LLM_RETRY})"
    assert nn.MAX_LLM_RETRY == llm_analyzer.MAX_LLM_RETRY, \
        "newton_one a llm_analyzer používají různý počet pokusů – konstanty se rozejdou"

    # Samotná rovnost by přežila i vlastní kopii se stejnou hodnotou, proto
    # kontrolujeme i zdroják: přiřazení MAX_LLM_RETRY v newton_one.py je zakázané.
    prirazeni = [n for n in ast.walk(strom())
                 if isinstance(n, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == "MAX_LLM_RETRY" for t in n.targets)]
    assert not prirazeni, \
        f"newton_one.py stále přiřazuje MAX_LLM_RETRY na řádku(s) {[p.lineno for p in prirazeni]}"
    print("  ✅ MAX_LLM_RETRY se importuje z models.py, v newton_one.py se nepřiřazuje")


def test_pouze_jeden_import_analizovat_llm():
    """_analizovat_llm se importuje jednou, na úrovni modulu (ne znovu ve wrapperu)."""
    aliasy = importovane_aliasy("src.newton_one.llm_analyzer")
    analyzovani = [a for a in aliasy if a[1] == "_analizovat_llm"]
    assert len(analyzovani) == 1, \
        f"_analizovat_llm se má importovat jednou, ne {len(analyzovani)}× " \
        f"(řádky {[a[0] for a in analyzovani]})"
    assert analyzovani[0][2] == "_llm", \
        f"Modulový alias má být _llm, ne {analyzovani[0][2]!r}"
    assert nn._llm is llm_analyzer._analizovat_llm, \
        "Modulový alias _llm neodkazuje na _analizovat_llm z llm_analyzer"
    print("  ✅ _analizovat_llm importovaný jednou na úrovni modulu jako _llm")


def test_wrapper_pouziva_modulovy_llm():
    """Wrapper musí volat modulový _llm – podvržení modulu se projeví i ve wrapperu."""
    puvodni = nn._llm
    volano = []

    def podvrzeny(text, zeme=""):
        volano.append((text, zeme))
        return {"ok": True, "ner": {}, "sentiment": "neutrální"}

    nn._llm = podvrzeny
    try:
        vysledek = nn._analizovat_llm("Text o tornádě.", "CZ")
    finally:
        nn._llm = puvodni

    assert volano == [("Text o tornádě.", "CZ")], \
        f"Wrapper nevolá modulový _llm, ale něco jiného (voláno: {volano})"
    assert vysledek["sentiment"] == "neutrální", "Wrapper musí vrátit výsledek podvržené funkce"
    print("  ✅ Wrapper _analizovat_llm volá modulový _llm (žádný skrytý import v těle)")


def test_konfigurace_se_cte_z_korene_repozitare():
    """Cesta k config.ini musí ukazovat do repozitáře, ne o úroveň výš."""
    assert os.path.exists(config_loader._llm_config_path), \
        f"config.ini nebyl nalezen na cestě {config_loader._llm_config_path}"
    assert os.path.normpath(config_loader._llm_config_path) == os.path.join(KOREN, "config.ini"), \
        f"Kanonická cesta neukazuje do kořene repozitáře: {config_loader._llm_config_path}"
    assert not hasattr(nn, "_llm_config_path"), \
        "newton_one.py stále definuje vlastní _llm_config_path (překrytí kanonického)"
    print(f"  ✅ Kanonická cesta existuje a leží v kořeni repozitáře: {config_loader._llm_config_path}")
