# -*- coding: utf-8 -*-

"""Test: site-specific strategie nesmí vrátit text se zbytky HTML/CSS."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.scraper.html_parser import extract_body_text

# Simulace starého archivu rozhlasu: div.field.body obsahuje CDATA s vnořenými
# značkami, <style> blokem, entitami a za článkem přilepenou patičkou webu.
HTML = """
<html><head>
  <meta property="og:site_name" content="Ostrava" />
</head><body>
  <div class="field field-perex">Dnešní den se zapíše černým písmem do dějin
  železniční dopravy. Rychlík narazil do zřícené mostní konstrukce.</div>
  <div class="field body"><![CDATA[
&lt;br clear="all"/&gt;
&lt;style&gt;.b-011b { background-color: #373840 !important; }&lt;/style&gt;
&lt;p&gt;Šest lidí zemřelo na místě, sedmý v nemocnici.&lt;/p&gt;
&lt;!-- wa data-asset-id="5aba4e38" --&gt;
&amp;nbsp;Reportáž natočila Andrea Čánová.
--> \ufeff Český rozhlas Zprávy Koronavirus Newslettery
  ]]></div>
</body></html>
"""

def test_site_specificke_html_neobsahuje_zbytky_html():
    """ZBD stripuje HTML/CSS/komentáře, ale zachová text článku."""
    text = extract_body_text(HTML)

    assert "<" not in text, "V textu zůstala HTML značka"
    assert ">" not in text, "V textu zůstala HTML značka"
    assert "background-color" not in text, "V textu zůstalo CSS"
    assert "#373840" not in text, "V textu zůstala CSS barva"
    assert "wa data-asset-id" not in text, "V textu zůstal HTML komentář"
    assert "Šest lidí zemřelo na místě" in text, "Ztratil se obsah článku"
    assert "Reportáž natočila Andrea Čánová" in text, "Ztratil se obsah článku"
    assert "\xa0" not in text, "V textu zůstal nbsp"
    assert "\ufeff" not in text, "V textu zůstal BOM"
    assert "Český rozhlas Zprávy" not in text, "V textu zůstala patička webu"
    assert "-->" not in text, "V textu zůstal oddělovač CDATA"
