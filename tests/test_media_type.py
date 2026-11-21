# -*- coding: utf-8 -*-
"""Test: ne-online řádky (Typ média != Online) se nescrapují, ale píší se do výstupu."""

import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CSV_TEXT = (
    '"Kód článku";"Datum publikování";"Název";"Zdroj";"Země";"Typ média"'
    ';"Anotace";"Plné znění";"Originální internetový zdroj";"Manuálně"\n'
    '"ID1";"";"Titulek online";"tn.cz";"CZ";"Online";"Anotačka";;'
    '"https://example.com/a";"N"\n'
    '"ID2";"";"Titulek televize";"Televize";"CZ";"Televize";"Anotačka 2";;'
    '"https://example.com/b";"O"'
)


def test_neonline_zdroj_se_nescrapuje(tmp):
    csv = os.path.join(tmp, "test_media_type.csv")
    with open(csv, "w", encoding="utf-8", newline="") as f:
        f.write(CSV_TEXT)

    from src.scraper.article_fetcher import nacti_z_ukazku_csv

    called = []
    with mock.patch("src.scraper.article_fetcher.nacit_artikl") as m:
        m.side_effect = lambda url, **kw: called.append(url)
        res = nacti_z_ukazku_csv(csv)

    online, offline = res[0], res[1]

    # Ne-online řádek neměl být scrapován
    assert not called, "Ne-online zdroj by neměl být scrapován!"
    # Paywall = 'ne' pro ne-online, Plné znění zůstává prázdné (z CSV)
    assert offline["Paywall"] == "ne", f"Paywall měl být 'ne', bylo {offline['Paywall']!r}"
    assert offline["Plné znění"] == "", "Plné znění ne-online by mělo zůstat prázdné"
    # Online řádek s prázdným textem -> default Paywall False (stávající chování)
    assert online["Paywall"] is False and online["Plné znění"] == ""
    # Sloupce, které jsou v test CSV přítomny, se objeví v obou řádcích
    for nazev in ("Kód článku", "Název", "Zdroj", "Typ média", "Anotace", "Manuálně"):
        assert nazev in online and nazev in offline, f"Schází {nazev}"
