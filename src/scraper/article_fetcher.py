# -*- coding: utf-8 -*-

# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "requests>=2.32.3",
# ]
# ///

# -*- coding: utf-8 -*-

"""Načítání plných textů článků z URL (Phase 3 – rate limiting)."""

import configparser as _configparser
# import cloudscraper
import datetime as _datetime
import os
import re
import requests
import time
# import urllib.error
# import urllib.request
from bs4 import BeautifulSoup
from urllib.parse import urlparse as _parse_url
from curl_cffi import requests
from src.detect_paywall import check_paywall
from src.newton_one.data_io import nacti_csv, ulozit_jsonl


# Načtení konfigurace scraperu z config.ini (Phase 3 – rate limiting)
_scraper_config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config.ini")
_cfg = _configparser.ConfigParser()
_cfg.read(_scraper_config_path)



def get_scraper_delay():
    """Vrátí prodlevu mezi pokusy o načtení článku (v sekundách)."""

    try:
        delay_str = _cfg.get("scraper", "delay")
        return int(delay_str)
    except (_configparser.NoSectionError, _configparser.NoOptionError):
        return 5


ENCODING_MAP: dict[str, str] = {
    "windows-1250": "cp1250",
    "latin-2": "iso-8859-2",
    "cp1250": "cp1250",
    "cp1252": "cp1252",
}


def get_article_encoding():
    """Vrátí default encoding článku z config.ini (fallback při absenci meta tagu)."""

    try:
        enc = _cfg.get("scraper", "article_encoding")
        return ENCODING_MAP.get(enc.lower(), enc)
    except (_configparser.NoSectionError, _configparser.NoOptionError):
        return "utf-8"  # výchozí fallback


# Singleton cache pro inicializaci modelů jednou (Phase 4 – optimalizace API volání)
from src.newton_one.models import ENCODING, JSONL_ENCODING, SLoupce
from src.newton_one.utils import is_valid_url


# HTML parsing (extract_title, extract_body_text) a _clean_text přes modulem
from src.scraper.html_parser import (_clean_text as html_clean_text,
                                     extract_body_text as _extract_body_text,
                                     extract_title as _extract_title,
                                     _remove_binary_garble)


# =============================================================================
# Funkce – načítání článku z URL
# =============================================================================


def nacit_artikl(url, timeout=30):
    """
    Načte plný text článku z dané URL.

    Parameters
    ----------
    url : str
        URL k článku (https://...).
    timeout : int
        Časový limit v sekundách pro HTTP požadavek (výchozí 30s).

    Vrací
    -----
    dict
        {'text': '<vyčistěný text článku>', 'title': '<název článku>'}
        Pokud je URL neplatná nebo se načtení nepodaří, vrátí prázdný dict.
    """

    if not url:
        return {}

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/140.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "cs-CZ,cs;q=0.9,en;q=0.8",
    }

    headers_jvpress = {
        "accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,"
            "image/avif,image/webp,image/apng,*/*;q=0.8,"
            "application/signed-exchange;v=b3;q=0.7"
        ),
        "accept-encoding": "gzip, deflate",
        "accept-language": "cs,en;q=0.9,sk;q=0.8,ja;q=0.7",
        "cache-control": "max-age=0",
        "priority": "u=0, i",
        "sec-ch-ua": "\"Not-A.Brand\";v=\"99\", \"Google Chrome\";v=\"157\", \"Chromium\";v=\"157\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"macOS\"",
        "sec-fetch-dest": "document",
        "sec-fetch-mode": "navigate",
        "sec-fetch-site": "none",
        "sec-fetch-user": "?1",
        "upgrade-insecure-requests": "1",
        "user-agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
        ),
    }

    # Cookie, která iDNES říká, že byl udělen souhlas
    cookies = {
        # souhlas pro iDnes, Expres.cz (obecně vydavatelství Marfa)
        "dCMP": "mafra=1111,all=1,reklama=1,part=0,cpex=1,google=1,gemius=1,id5=1,nase=1111,groupm=1,piano=1,seznam=1,geozo=0,czaid=1,click=1,vendors=full,verze=2,",
        "adsCMP": "czaid=1,groupm=1,id5=1,gemius=1,seznam=1,cpex=1,piano=1,full=1,base=1,google=1,purposes=1,firstPurpose=1,publisher=1111,aab=5",

        # 2. Souhlas pro Seznam / Didomi rozhraní (často vyžadováno na kurzy.cz)
        "FCCDCF": "%5Bnull%2Cnull%2Cnull%2C%5B%22CQqopgAQqopgAEsACBCSCwFoAP_gAEPgAATIMGgBBCFkASFBACBSAIoAQAAGx5BACEAAAABAAgAABAICIAwCAAAIAAQAFAAAAAAAkAAAIAAAAABAAECAAAAALAAAAEAQACAAJSAEAAEAACAAAEAAAgFAEQAAAAAAQgAAiAAgQAKAQYgCgAAEEAABACAAAACYIAAAASEAAAMAEAAAwkRQkQlAiAAAAgAAABAIAAAAAAAAAAAAAAAAgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIMGgBBCFkASFBACBSgIoAAAAWx5AACEAAAABAAgAABAICIAwCEAAAAEAAEAAAAAAAgAAAIAAAAABAAECAAAAALAAAAEAQACAAASAEAAEAACAAAEAAAgFAEQAAAAAAQAAAiQAgQAKAQQgCAAAAEAABACAAAACYIAABASEAAAMAEAAAwkRAkAlAiAAAAgAAABAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIAA.IMGgBBCFkASFBACBSgIoAQAAWx5BACEAAAABAAgAABAICIAwCEAAIAEQAFAAAAAAAkAAAIAAAAABAAECAAAAALAAAAEAQACAAJSAEAAEAACAAAEAAAgFAEQAAAAAAQgAAiQAgQAKAQYgCgAAEEAABACAAAACYIAABASEAAAMAEAAAwkRQkQlAiAAAAgAAABAIAAAAAAAAAAAAAAAAgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIA.f_wAAAAAAAA%22%2C%222~442.494.817.1025.1029.1097.2072.2205.7131~dv.%22%2C%22FCB73613-2551-4DB0-8D3C-CBC4F4C8B681%22%5D%2Cnull%2Cnull%2C%5B%5B32%2C%22%5B%5C%22d5254f3f-cc58-492a-8efa-e8aaf301ed75%5C%22%2C%5B1789570549%2C506000000%5D%5D%22%5D%5D%5D",
        "FCNEC": "%5B%5B%22AKsRol_nN4j5V8GN372jPAVGpEArN0x4_aVjZ03nfTK74Ckh8aBf9vvAb1v96WMNGDjdTDZYLvzt6iCtguaaitGGH11muvwFJoKyRO-AXGTveHwTw4d0l5FrQZ8keKWmOQeEFf6Y2RALwpnDabwyZmUZs6apMU6iCw%3D%3D%22%5D%5D",
        "GAICA": "1692026165550b5Zp7j4Nv1K81QdYOiC2609"

        # ct24 vyžaduje, aby se nepužily cookies (jinak vrátí 403)
    }

    response = None
    text = None
    title = None
    try:
        if "ct24." in url:
            response = requests.get(url)
        elif "jvpress." in url:
            response = requests.get(url, headers=headers_jvpress, cookies=cookies)
        else:
            response = requests.get(url, cookies=cookies)
        response.raise_for_status()
    except requests.RequestsError as exc:
        print(f"⚠️ Chyba načítání {url}: {exc}")
        return {"text": "", "title": "", "paywall": "ne"}

    # Detekce encodingu z meta tagu charset (nebo fallback)
    soup = BeautifulSoup(response.content, "html.parser")
    print(f"📝 Detekován encoding pro {url}: {soup.original_encoding}")
    html = str(soup)
    if soup.title:
        title = soup.title.string
    else:
        title = ""
    text = _extract_body_text(html) or ""

    result = {"text": text, "title": title, "paywall": check_paywall(html, url)}

    # Validace: pokud je text krátký a vypadá jako binární data, vyhodíme ho

    print(f"✅ Načteno: {url[:80]}{'...' if len(url) > 80 else ''}")
    return result



def nacit_batch_artikul(items, timeout=30):
    """
    Načte plné texty článků z daného seznamu URL.

    Parameters
    ----------
    items : list[tuple[int, dict[str, str], str]]
        Seznam (index_1based, raw_radek, url) k článkům.
    timeout : int
        Časový limit v sekundách pro HTTP požadavek (výchozí 30s).

    Vrací
    -----
    list[dict]
        Výsledky odpovídající pořadí vstupních URL. Prázdný dict pro chybné URL.
    """
    results = []
    delay = get_scraper_delay()
    for i, (index_1based, raw_radek, url) in enumerate(items):
        vysledek = nacit_artikl(url, timeout=timeout)
        if vysledek:
            vysledek["index"] = index_1based  # 1-based index pro přiřazení zpět do CSV řádku
        results.append(vysledek)

        # Rate limiting – krátká prodleva mezi pokusy o načtení článku
        if delay > 0 and i < len(items) - 1:
            time.sleep(delay)

    print(f"\n✅ Batch načteno {len(results)} URL, úspěšně: {sum(1 for r in results if r.get('text'))}")
    return results


def nacti_z_ukazku_csv(cesta_csv):
    """
    Načte CSV soubor, extrahuje URL článků a pro každé platné URL načte plný text.

    Logika: jeden průchod daty – při čtení řádku se rozhodneme, zda jej scrapovat
    (pokud nemá Plné znění vyplněno). Načtené výsledky jsou později připojeny
    k odpovídajícímu řádku.

    Parameters
    ----------
    cesta_csv : str
        Cesta k vstupnímu CSV souboru.

    Vrací
    -----
    list[dict]
        Seznam přetvořených řádků se sloupci z CSV a případně s vyplněným
        'Plné znění' a 'Paywall'.
    """
    if not os.path.exists(cesta_csv):
        print(f"❌ Vstupní CSV soubor neexistuje: {cesta_csv}")
        exit()

    # Načíst raw řádky z CSV (pouze data, bez transformací)
    raw_radky = nacti_csv(cesta_csv)
    if not raw_radky:
        print("⚠️ Žádné řádky k zpracování.")
        return []

    # Připojit výsledky zpět do CSV dat – jeden průchod pro transformaci
    vysledky = []

    for raw_radek in raw_radky:
        vysledek = {}
        for sloupec in SLoupce:
            nazev = sloupec["nazev"]
            if nazev not in raw_radek:
                continue

            hodnota = raw_radek[nazev]

            if sloupec.get("strip_space"):
                hodnota = html_clean_text(hodnota)

            if not hodnota:
                hodnota = ""

            if nazev == "Datum publikování":
                date_str = hodnota.strip()
                for fmt in ("%Y-%m-%d", "%d.%m.%Y %H:%M"):
                    try:
                        hodnota = _datetime.datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
                        break
                    except ValueError:
                        continue

            if nazev == "Dosah" and sloupec.get("typ") == int:
                try:
                    hodnota = int(float(hodnota))
                except (ValueError, TypeError):
                    hodnota = ""

            vysledek[nazev] = hodnota

        # Scrapování probíhá pouze pro online zdroje. Zdroj, který není online,
        # nelze scrapovat – řádek se do výstupu zkopíruje jako sledované sloupce
        # (včetně případných prázdných hodnot) a Paywall se nastaví na 'ne'.
        if raw_radek.get("Typ média") == "Online":
            plne_zneni = raw_radek.get("Plné znění") or ""
            url = (raw_radek.get("Originální internetový zdroj") or "").strip()

            if plne_zneni == "":
                if raw_radek.get("Zdroj") in ("czpravy.cz", "auto.tn.nova.cz", "tn.cz", "tnbiz.cz", "cssd.cz", "cz.sputniknews.com", "vrbnopp.cz", "belkovice-lastany.cz", "enviweb.cz", "firststyle.cz", "mesto-beroun.cz", "asocr.cz", "mediashow.cz", "praha16.eu", "energy-hub.cz", "irozhlas.cz", "halonoviny.cz", "aeronet.news", "ruik.cz", "euro.cz", "ceska-media.cz", "magazin.aktualne.cz", "odkazovac.cz", "tv.iDnes.cz", "epochtimes.cz", "akceplzen.cz", "crzpravy.cz", "sport.iDNES.cz", "denikpravda.cz", "denikvektor.cz", "vitkov.info", "stramberk.cz", "vlcoun.cz", "iportal24.cz", "kscm.cz", "pedagogicke.info", "cysnews.cz", "trinecko.cz", "ehutnik.cz"):
                    print(f"❌ {raw_radek.get('Zdroj')} není funkční, přeskakuji scrapování plného textu")
                    vysledek["Plné znění"] = ""
                    vysledek["Paywall"] = False
                elif not is_valid_url(url):
                    # Bez platné URL nelze článek načíst – řádek se pouze zkopíruje
                    print(f"⚠️ {raw_radek.get('Zdroj')} nemá platnou URL ({url!r}), přeskakuji scrapování plného textu")
                    vysledek["Plné znění"] = ""
                    vysledek["Paywall"] = "ne"
                else:
                    t = nacit_artikl(url)
                    vysledek["Plné znění"] = t.get("text", "")
                    vysledek["Paywall"] = t.get("paywall", "ne")
            else:
                vysledek["Plné znění"] = plne_zneni
                vysledek["Paywall"] = "ne"
        else:
            print(f"⏭️ {raw_radek.get('Typ média')} – zdroj není online, přeskakuji scrapování plného textu")
            vysledek["Paywall"] = "ne"

        vysledky.append(vysledek)

    print(f"\n✅ Načteno z CSV {len(raw_radky)} řádků, článků načteno: {sum(1 for r in vysledky if r.get('Plné znění'))}")
    return vysledky
