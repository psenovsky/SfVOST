# -*- coding: utf-8 -*-
"""Společné nastavení testů.

Zajišťuje, že testy mají k dispozici config.ini
(i na čistém checkoutu, kde je config.ini ignorován) a neovlivňují se navzájem
globálními monkeypatchi.
"""

import shutil
import sys
from pathlib import Path

import pytest

KOREN = Path(__file__).resolve().parents[1]
CONFIG = KOREN / "config.ini"
SABLONA = KOREN / "template" / "config.ini"

_vytvoren_config = False


def pytest_configure(config):
    """Na čistém checkoutu dočasně vytvoří config.ini ze šablony."""
    global _vytvoren_config
    if not CONFIG.exists() and SABLONA.exists():
        shutil.copyfile(SABLONA, CONFIG)
        _vytvoren_config = True


def pytest_unconfigure(config):
    """Po testech odstraní config.ini, který vytvořila šablona."""
    if _vytvoren_config:
        CONFIG.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def obnovit_globalni_stav(monkeypatch):
    """Po každém testu vrátí globální objekty, které testy přepisují."""
    monkeypatch.setattr(sys, "argv", sys.argv.copy())

    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", urllib.request.urlopen)

    import newton_one as nn
    from src.newton_one import llm_analyzer

    for nazev in ("_analizovat_ner_llm", "_ověřit_endpoint", "_llm"):
        if hasattr(nn, nazev):
            monkeypatch.setattr(nn, nazev, getattr(nn, nazev))

    for nazev in ("_check_llm_config", "_normalizuj_vysledek"):
        if hasattr(llm_analyzer, nazev):
            monkeypatch.setattr(llm_analyzer, nazev, getattr(llm_analyzer, nazev))


@pytest.fixture
def tmp(tmp_path):
    """Dočasný adresář jako řetězec pro starší testy (nové použijí tmp_path)."""
    return str(tmp_path)
