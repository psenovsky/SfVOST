# Testy projektu

## Automatické Python testy

Testy se spouští z kořene repozitáře pomocí pytestu:

```bash
uv run pytest
```

Jednotlivý test nebo soubor:

```bash
uv run pytest tests/test_llm_normalizace.py -v
```

`pyproject.toml` nastavuje `testpaths = ["tests"]` a `pythonpath = ["."]`,
takže není potřeba ručně upravovat `PYTHONPATH`. `tests/conftest.py` po každém
testu obnoví globální objekty, které testy přepisují (`sys.argv`, `urlopen`,
funkce v `newton_one` a `llm_analyzer`), a pokud v čistém checkoutu chybí
`config.ini`, dočasně ho vytvoří z `template/config.ini`.

Přehled automatických testů:

| Soubor | Co ověřuje |
| --- | --- |
| `test_imports.py` | jednotnou LLM vrstvu bez překrytých definic |
| `test_failure_counter.py` | počítání neúspěšných LLM analýz ve shrnutí |
| `test_llm_retry_break.py` | retry smyčku volání endpointu |
| `test_llm_normalizace.py` | normalizaci neočekávaných odpovědí LLM |
| `test_resume.py` | průběžné ukládání a navázání po pádu |
| `test_resume_failed_llm.py` | opakované zpracování selhaných záznamů a `--opravit` |
| `test_duplicitni_kody.py` | duplicitní kódy ve vstupu |
| `test_media_type.py` | ne-online zdroje se nescrapují |
| `test_html_parser_residual_tags.py` | čištění HTML/CSS z článků |

## Ruční diagnostiky

Skripty v `tests/diagnostika/` se **nesbírají pytestem** (nemají prefix
`test_`) a většinou sahají na živé weby, takže nejsou deterministické.
Spouštějte je ručně z kořene repozitáře, například:

```bash
uv run python tests/diagnostika/iDnes_diagnose.py
uv run python tests/diagnostika/iDnes_detail.py
```

## R skripty

Kontrolní skripty třídy `DataNewton` jsou v `tests/R/`. Nejsou součástí
pytestu; předpokládají nainstalované R balíčky a data v adresáři `data/`:

```bash
Rscript tests/R/test_data_newton.R
Rscript tests/R/test_okrajove.R
Rscript tests/R/test_porovnani.R
```

Malá vstupní data pro R skripty jsou v `tests/data/`. Adresář `tmp/` slouží
nadále jen pro ad-hoc výstupy a experimenty.
