# -*- coding: utf-8 -*-
"""Test Planu 4: normalizace odpovědi LML proti neočekávanému formátu.

Ověřuje, že rozbitá (ale parsovatelná) odpověď endpointu NESMÍ shodit celý běh:
  1. 'ner' jako pole místo objektu → prázdné entity, analýza se zachová,
  2. chybějící / null sentiment → ok=False (řádek se zpracuje znovu podle Planu 2),
  3. sentiment jako pole → prázdný řetězec místo AttributeError,
  4. 'klíčová slova' jako řetězec → seznam, dezinformace null → prázdno,
  5. první prvek pole není objekt (string/číslo) → neúspěch, ne výjimka,
  6. rozbitý řádek nepřeruší zpracování následujícího řádku,
  7. všechny varianty jsou JSON serializovatelné (ulozit_radku_jsonl to vyžaduje).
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

KATEGORIE = ("PER", "ORG", "LOC", "GPE", "DATE", "FAC")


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


def spust(chovani, text="Příspěvek o tornádu v Praze."):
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
            v = llm_analyzer._analizovat_llm(text, "CZ")
        return v, stav["pocet"], buf.getvalue()
    finally:
        urllib.request.urlopen = puvodni_urlopen
        llm_analyzer._check_llm_config = puvodni_konfigurace


def jednou(vysledek):
    """Chování endpointu: vždy stejná odpověď."""
    return lambda n: FakeResponse(obal_obsahu(vysledek))


def zkontroluj_typy(v, nazev):
    """Výsledek musí mít očekávané typy a musí jít zapsat do JSONL."""
    assert set(v["ner"].keys()) == set(KATEGORIE), f"{nazev}: chybí klíče NER ({v['ner'].keys()})"
    for klic, hodnoty in v["ner"].items():
        assert isinstance(hodnoty, list), f"{nazev}: NER[{klic}] musí být seznam, got {type(hodnoty).__name__}"
    assert isinstance(v["sentiment"], str), f"{nazev}: sentiment musí být řetězec"
    assert isinstance(v["dezinformace"], str), f"{nazev}: dezinformace musí být řetězec"
    assert isinstance(v["klíčová slova"], list), f"{nazev}: klíčová slova musí být seznam"
    json.dumps(v, ensure_ascii=False)  # musí projít zápisem do výstupního JSONL


def test_ner_jako_pole():
    """'ner': [] místo objektu → žádná výjimka, prázdné entity, analýka se zachová."""
    v, pocet, vystup = spust(jednou([{"ner": [], "sentiment": "Negativní", "klíčová slova": ["tornádo"]}]))
    zkontroluj_typy(v, "ner jako pole")
    assert v["ner"] == {klic: [] for klic in KATEGORIE}, f"ner musí být prázdná struktura, got {v['ner']}"
    assert v["sentiment"] == "negativní" and v["klíčová slova"] == ["tornádo"]
    assert v["ok"] is True, "Platný sentiment = úspěšná analýza, i když je NER prázdné"
    assert pocet == 1, f"Úspěšná odpověď musí skončit po 1 volání (got {pocet})"
    assert "neočekávaný typ" in vystup, "O neočekávaném typu 'ner' se musí český varovně informovat"
    print("  ✅ 'ner': [] → prázdné entity, sentiment zachován, ok=True")


def test_sentiment_null():
    """'sentiment': null → žádná výjimka, prázdný sentiment, ok=False (řádek se zopakuje)."""
    v, pocet, _ = spust(jednou([{"ner": {"PER": ["Petr Pavel"]}, "sentiment": None, "dezinformace": "ne"}]))
    zkontroluj_typy(v, "sentiment null")
    assert v["sentiment"] == "", "null sentiment musí degradovat na prázdný řetězec"
    assert v["ner"]["PER"] == ["Petr Pavel"], "Funkční část odpovědi se nesmí zahodit"
    assert v["dezinformace"] == "ne"
    assert v["ok"] is False, "Odpověď bez sentimentu není úspěšná analýza (Plan 2 ji znovu zpracuje)"
    assert pocet == MAX_LLM_RETRY, f"Neúplná odpověď se má opakovat ({MAX_LLM_RETRY}×), got {pocet}"
    print(f"  ✅ 'sentiment': null → sentiment='', ok=False, {pocet}× pokus")


def test_sentiment_jako_pole():
    """'sentiment': [...] → žádná AttributeError, ale prázdný řetězec a ok=False."""
    v, _, vystup = spust(jednou([{"ner": {}, "sentiment": ["negativní"]}]))
    zkontroluj_typy(v, "sentiment jako pole")
    assert v["sentiment"] == "", "Seznam není platný sentiment"
    assert v["ok"] is False
    assert "Sentiment_LLM" in vystup, "Varování musí uvádět sloupec, kterého se týká"
    print("  ✅ 'sentiment': ['negativní'] → sentiment='', ok=False, české varování")


def test_klicova_slova_a_dezinformace():
    """'klíčová slova' jako řetězec a 'dezinformace' jako null → správné typy."""
    v, _, _ = spust(jednou([{
        "ner": {"PER": "Petr Pavel", "ORG": {"spolecnost": "PČR"}, "LOC": None},
        "sentiment": "neutrální",
        "dezinformace": None,
        "klíčová slova": "tornádo",
    }]))
    zkontroluj_typy(v, "klíčová slova / dezinformace")
    assert v["klíčová slova"] == ["tornádo"], f"Řetězec musí být seznam, got {v['klíčová slova']!r}"
    assert v["ner"]["PER"] == ["Petr Pavel"], "Řetězec v kategorii NER musí být seznam"
    assert v["ner"]["ORG"] == [] and v["ner"]["LOC"] == [], "Objekt/null v NER → prázdný seznam"
    assert v["dezinformace"] == ""
    assert v["ok"] is True
    print("  ✅ 'klíčová slova' jako text → seznam, dezinformace null → ''")


def test_prvek_neni_objekt():
    """Pole místo objektu (['ahoj']) → neúspěch, ne výjimka."""
    for neuspechny in (["ahoj"], [42], [None], {}):
        v, pocet, _ = spust(jednou(neuspechny))
        zkontroluj_typy(v, f"prvek není objekt ({neuspechny!r})")
        assert v["ok"] is False, f"{neuspechny!r} není platná analýza"
        assert v["ner"] == {klic: [] for klic in KATEGORIE}
        assert pocet == MAX_LLM_RETRY, f"Má být {MAX_LLM_RETRY} pokusů, got {pocet}"
    print(f"  ✅ neobjektový prvek pole / slovník → ok=False, {MAX_LLM_RETRY}× pokus, žádná výjimka")


def test_rozbity_radek_nezastavi_dalsi():
    """Rozbitá odpověď na prvním řádku nesmí zabránit zpracování druhého."""
    rozbit = [{"ner": {"PER": None}, "sentiment": 5}]
    spustny = [{"ner": {"PER": ["Petr Pavel"]}, "sentiment": "negativní", "klíčová slova": ["tornádo"]}]

    prvni, _, _ = spust(jednou(rozbit))
    assert prvni["ok"] is False, "Rozbitý řádek musí být označen jako neúspěšný"

    druhy, pocet, _ = spust(jednou(spustny), text="Druhý příspěvek o požáru.")
    zkontroluj_typy(druhy, "řádek po rozbitém")
    assert druhy["ok"] is True and druhy["ner"]["PER"] == ["Petr Pavel"], \
        "Následující řádek musí být zpracován normálně"
    assert pocet == 1
    print("  ✅ rozbitý řádek degradoval na stub, následující řádek zpracován normálně")


def test_vsechny_varianty_lze_zapsat():
    """Každá rozbitá varianta musí jít uložit do výstupního JSONL."""
    varianty = [
        [], [{}], [None], ["text"], [42],
        [{"ner": None}], [{"ner": []}], [{"ner": {"PER": "x", "ORG": 5, "LOC": None}}],
        [{"ner": {"PER": [None, 7, "Petr"]}}],
        [{"sentiment": None}], [{"sentiment": 1}], [{"sentiment": ["a"]}],
        [{"sentiment": "  "}],
        [{"ner": {}, "sentiment": "negativní", "dezinformace": 7, "klíčová slova": "jedno"}],
        [{"ner": {}, "sentiment": "negativní", "klíčová slova": {"a": 1}}],
    ]
    for varianta in varianty:
        v, _, _ = spust(jednou(varianta))
        zkontroluj_typy(v, f"varianta {varianta!r}")
    print(f"  ✅ {len(varianty)} rozbitých variant → všechny s očekávanými typy a zapsatelné do JSON")


def test_normalizace_vyhodi_vyjadku():
    """Poslední pojistka: kdyby normalizace přesto vyhodila výjimku, běh nesmí spadnout."""
    puvodni = llm_analyzer._normalizuj_vysledek
    llm_analyzer._normalizuj_vysledek = lambda post: (_ for _ in ()).throw(TypeError("neočekávaná chyba"))
    try:
        v, _, vystup = spust(jednou([{"ner": {"PER": ["Petr Pavel"]}, "sentiment": "negativní"}]))
    finally:
        llm_analyzer._normalizuj_vysledek = puvodni
    zkontroluj_typy(v, "výjimka v normalizaci")
    assert v["ner"] == {klic: [] for klic in KATEGORIE} and v["sentiment"] == ""
    assert v["ok"] is False, "Výjimka při normalizaci musí snížit příznak ok na False"
    assert "neočekávaný formát odpovědi LLM" in vystup, "Chyba normalizace musí být ohlášena česky"
    print("  ✅ výjimka v normalizaci → stub, ok=False, české varování")
