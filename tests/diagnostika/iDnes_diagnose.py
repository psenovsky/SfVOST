# -*- coding: utf-8 -*-
"""Diagnostikuje, zda se iDNES handler kod spusti pri zpracovani URL."""

import re as _re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.scraper.html_parser import (
    extract_body_text,
    _extract_iDnes_sections,
    extract_title,
    _clean_text,
)


def find_matching_close(html, open_tag_start):
    """Nacte odpovidajici closing tag pro opening div/tag."""
    def _is_html_comment(tag_content):
        return tag_content.startswith('<!--')

    abs_depth = 0
    for i in range(open_tag_start):
        if html[i] == '<':
            end_gt = html.find('>', i)
            if end_gt != -1:
                tag_content = html[i:end_gt + 1].lower()
                if _is_html_comment(tag_content):
                    continue
                if tag_content.startswith('<div') and not tag_content.startswith('</'):
                    abs_depth += 1
                elif tag_content == '</div>':
                    abs_depth -= 1

    target_depth = abs_depth
    depth = abs_depth
    for i in range(open_tag_start, len(html)):
        if html[i] == '<':
            end_gt = html.find('>', i)
            if end_gt != -1:
                tag_content = html[i:end_gt + 1].lower()
                if tag_content.startswith('<div') and not tag_content.startswith('</'):
                    depth += 1
                elif tag_content == '</div>':
                    depth -= 1
                    if depth <= target_depth:
                        return end_gt + 1

    for i in range(open_tag_start, len(html)):
        if html[i:i+4] == '</div>':
            return i + 6

    return None


def main():
    url = "https://www.idnes.cz/zpravy/domaci/tornado-hodoninsko-chmu-pocasi-boure.A210624_224841_domaci_vlc"

    # Nacist HTML
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; SfVOST-Scraper/1.0)"}
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        html_bytes = response.read()

    # Detekce encodingu z meta tagu charset
    html_preview = html_bytes[:512].decode("ascii", errors="ignore")
    charset_match = _re.search(r'<meta[^>]+charset=["\']?([^;"\'>\s]+)', html_preview, _re.IGNORECASE)
    if charset_match:
        encoding_name = charset_match.group(1).strip().lower()
        encoding_map = {
            "windows-1250": "cp1250", "latin-2": "iso-8859-2", "cp1250": "cp1250", "cp1252": "cp1252",
        }
        encoding = encoding_map.get(encoding_name, encoding_name)
    else:
        encoding = "utf-8"

    print("Detekovany encoding pro URL (%d znaků): %s" % (len(html_bytes), encoding))

    html_content = html_bytes.decode(encoding, errors="replace")
    # Odstranit binarni sum
    html_content = _re.sub(r'[^\x20-\xff]', '', html_content)
    print("Delka HTML po clisteni: %d" % len(html_content))

    # === Krok 1: Zkontrolovat regex Strategie 0a (iDNES meta tag) ===
    idnes_meta_pattern = r'<meta[^>]*name=["\']cXenseParse:qiw-ostrov["\'][^>]*content=["\']idnes["\']'
    match = _re.search(idnes_meta_pattern, html_content, _re.IGNORECASE | _re.DOTALL)
    print("\n=== Strategie 0a: regex cXenseParse:qiw-ostrov ===")
    print("Shoduje se regex? %s" % ("ANO" if match else "NE"))
    if match:
        print("Match: %s" % (match.group()[:200] or ""))

    # Zkusit i jinou variantu - cXenseParse:qiw-content
    idnes_meta_alt = r'<meta[^>]*name=["\']cXenseParse:qiw-content["\'][^>]*content=["\']premium["\']'
    match2 = _re.search(idnes_meta_alt, html_content, _re.IGNORECASE | _re.DOTALL)
    print("\n=== Alternative regex cXenseParse:qiw-content (premium)? ===")
    print("Shoduje se? %s" % ("ANO" if match2 else "NE"))
    if match2:
        print("Match: %s" % (match2.group()[:200] or ""))

    # Hledat vsechny meta tagy s itemprop/cXenseParse/opener
    all_meta = _re.findall(r'<meta[^>]+>', html_content)
    idnes_related_meta = [m for m in all_meta if any(kw.lower() in (m + ' ').replace(' ', '_') for kw in ['opener', 'itemprop', 'cXenseParse'])]
    print("\n=== Meta tagy s opener/itemprop/cXenseParse ===")
    for m in idnes_related_meta:
        print("  " + m)

    # Vsechny itemprop v HTML
    desc_divs = _re.findall(r'itemprop=["\']([^"\']+)["\']', html_content, _re.IGNORECASE)
    print("\n=== Vsechny unikatni itemprop ===")
    unique_items = set(desc_divs)
    for ip in sorted(unique_items):
        count = desc_divs.count(ip)
        print("  " + ip + ": %sx" % count)

    # Hledat opener div
    opener_match = _re.search(r'<div[^>]*class="[^"]*opener[^"]*"[^>]*/?>', html_content, _re.IGNORECASE | _re.DOTALL)
    print("\n=== Opener div nalezen? === %s" % ("ANO" if opener_match else "NE"))
    if opener_match:
        end_pos = find_matching_close(html_content, opener_match.end())
        if end_pos is not None and (end_pos - opener_match.start()) > 50:
            section_html = html_content[opener_match.start():end_pos]
            print("Opener text (%d znaků):" % len(section_html))
            print(section_html[:800])

    # Hledat articleBody div
    body_match = _re.search(r'<div[^>]*itemprop=["\']articleBody["\'][^>]*/?>', html_content, _re.IGNORECASE | _re.DOTALL)
    print("\n=== articleBody div nalezen? === %s" % ("ANO" if body_match else "NE"))
    if body_match:
        end_pos = find_matching_close(html_content, body_match.end())
        if end_pos is not None and (end_pos - body_match.start()) > 50:
            section_html = html_content[body_match.start():end_pos]
            print("articleBody text (%d znaků):" % len(section_html))
            paras = _re.findall(r'<p[^>]*>(.*?)</p>', section_html, _re.DOTALL)
            for p in paras[:5]:
                clean = _clean_text(_re.sub(r'<[^>]+>', ' ', p))
                print("  " + (clean[:200] or ""))

    # === Krok 2: Zavolat _extract_iDnes_sections ===
    print("\n=== Zavolani _extract_iDnes_sections ===")
    result = _extract_iDnes_sections(html_content)
    if result:
        print("Vysledek (%d znaků):" % len(result))
        print((result or "")[:600])
    else:
        print("PRAZDNY VYSLEDEK!")

    # === Krok 3: Zavolat extract_body_text a sledovat vysledek ===
    print("\n=== Zavolani extract_body_text ===")
    text = extract_body_text(html_content)
    if text:
        print("Vysledek (%d znaků):" % len(text))
        print((text or "")[:600])
    else:
        print("PRAZDNY VYSLEDEK!")

    # === Krok 4: Testy ostatnich strategi (article, main) ===
    html_no_scripts = _re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=_re.IGNORECASE | _re.DOTALL)
    html_no_styles = _re.sub(r'<style[^>]*>.*?</style>', '', html_no_scripts, flags=_re.IGNORECASE | _re.DOTALL)

    article_match = _re.search(r'<article[^>]*>(.*?)</article>', html_no_styles, _re.IGNORECASE | _re.DOTALL)
    print("\n=== Strategie 2: <article> tag ===")
    if article_match:
        text_art = _clean_text(_re.sub(r'<[^>]+>', ' ', article_match.group(1)))
        print("Nalezeno (%d znaků):" % len(text_art))
        print((text_art or "")[:400])
    else:
        print("NE nalezeno")

    main_match = _re.search(r'<main[^>]*>(.*?)</main>', html_no_styles, _re.IGNORECASE | _re.DOTALL)
    print("\n=== Strategie 3: <main> tag ===")
    if main_match:
        text_main = _clean_text(_re.sub(r'<[^>]+>', ' ', main_match.group(1)))
        print("Nalezeno (%d znaků):" % len(text_main))
        print((text_main or "")[:400])
    else:
        print("NE nalezeno")

    # Strategie 4 (paragraph filter)
    all_paras = _re.findall(r'<p[^>]*>(.*?)</p>', html_no_styles, _re.DOTALL)
    print("\n=== Strategie 4: <p> tagy ===")
    if len(all_paras) > 5:
        print("Nalezeno %d paragraphů (>5, strategie se spusti)" % len(all_paras))
        filtered = []
        for p in all_paras[:12]:
            clean_p = _clean_text(_re.sub(r'<[^>]+>', ' ', p))
            if len(clean_p) > 30:
                first_word = clean_p.split()[0].lower() if clean_p.split() else ""
                skip_kw = ['menu', 'hlavní menu', 'zavrit menu', 'souhlas', 'cookies']
                if any(kw in first_word for kw in skip_kw):
                    continue
                link_count = len(_re.findall(r'[A-Z][a-záéíýůÁÉÍÝŮáéíýů]+(?:\s+[A-Z][a-záéíýůÁÉÍÝŮáéíýů]+)+', clean_p.lower()))
                if link_count > 3 and len(clean_p) < 500:
                    continue
                filtered.append(clean_p)
        if filtered:
            combined = _clean_text(' '.join(filtered))
            print("Po filtrovani: %d znaků (%d paragraphs)" % (len(combined), len(filtered)))
            print((combined or "")[:400])
    else:
        print("%d paragraphů (<=5, strategie se NESpusti)" % len(all_paras))

    # Strategie 5 (fallback strip_html)
    stripped = _clean_text(_re.sub(r'<[^>]+>', ' ', html_no_styles))
    paragraphs_list = [p.strip() for p in stripped.split(' ') if len(p.strip()) > 20]
    print("\n=== Strategie 5: fallback strip ===")
    print("Paragraphs >20 znaků: %d (musi byt >10)" % len(paragraphs_list))
    if len(paragraphs_list) > 10:
        article_text = ' '.join(paragraphs_list[8:])
        print((article_text or "")[:400])

    # Strategie 6 (OG description)
    desc_match = _re.search(r'property=["\']og:description["\'][^>]*content=["\']([^"\']+)["\']', html_content, _re.IGNORECASE)
    print("\n=== Strategie 6: OG description ===")
    if desc_match:
        text_desc = _clean_text(_re.sub(r'<[^>]+>', ' ', desc_match.group(1)))
        print("Nalezeno (%d znaků):" % len(text_desc))
        print((text_desc or "")[:400])
    else:
        print("NE nalezeno")


if __name__ == "__main__":
    main()
