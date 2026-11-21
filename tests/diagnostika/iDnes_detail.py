# -*- coding: utf-8 -*-
"""Diagnostika _extract_iDnes_sections - co je nalezeno, kdekde a jaky text se vrati."""

import re as _re


def find_matching_close(html, open_tag_start):
    """Načte odpovidajici closing tag pro opening div/tag."""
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
    import urllib.request
    
    url = "https://www.idnes.cz/zpravy/domaci/tornado-hodoninsko-chmu-pocasi-boure.A210624_224841_domaci_vlc"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; SfVOST-Scraper/1.0)"})
    with urllib.request.urlopen(req, timeout=30) as response:
        html_bytes = response.read()

    # cp1250
    html_preview = html_bytes[:512].decode("ascii", errors="ignore")
    charset_match = _re.search(r'<meta[^>]+charset=["\']?([^;"\'>\s]+)', html_preview, _re.IGNORECASE)
    if charset_match:
        encoding_name = charset_match.group(1).strip().lower()
        encoding_map = {"windows-1250": "cp1250", "latin-2": "iso-8859-2", "cp1250": "cp1250", "cp1252": "cp1252"}
        encoding = encoding_map.get(encoding_name, encoding_name)
    else:
        encoding = "utf-8"

    html_content = html_bytes.decode(encoding, errors="replace")
    html_content = _re.sub(r'[^\x20-\xff]', '', html_content)

    # Simulovat co deje _extract_iDnes_sections krok po kroku

    print("=== KROK 1: Najit vsechny div tagy s 'opener' v class nebo itemprop='description' ===")
    def _is_opener_tag(tag_content):
        clean = tag_content.lower().replace(' ', '')
        if 'itemprop' in clean:
            itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', clean, _re.IGNORECASE)
            if 'description' in itemprops and 'articlebody' not in itemprops:
                return True
        classes = _re.findall(r'class=["\']([^"\']*)["\']', tag_content, _re.IGNORECASE)
        for cls in classes:
            if 'opener' in cls.lower():
                return True
        return False

    opener_matches = []
    for m in _re.finditer(r'<(?:div|section)[^>]*>', html_content):
        if _is_opener_tag(m.group()):
            opener_matches.append((m.start(), m.end(), m.group()[:150]))
    
    print("Nalezeno %d opener div tagů:" % len(opener_matches))
    for pos, end, text in opener_matches:
        print("  Pozice start=%d, end=%d" % (pos, end))
        # Zkusit najít odpovídajici closing tag
        close_pos = find_matching_close(html_content, end)
        if close_pos is not None:
            section_len = close_pos - pos
            print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))
            # Zkusit extrahovat text z p tagů v sekci
            paras = _re.findall(r'<p[^>]*>(.*?)</p>', html_content[pos:close_pos], _re.DOTALL)
            print("  -> Nalezeno %d <p> tagů" % len(paras))
            if paras:
                clean_paras = [_clean_text(_re.sub(r'<[^>]+>', ' ', p)) for p in paras]
                parts = [p for p in clean_paras if len(p) > 30 and not any(kw in (p + ' ').lower()[:100] for kw in ['reklama', 'souhlas'])]
                print("  -> Po filtrovani %d paragraphs" % len(parts))
            else:
                raw = _clean_text(_re.sub(r'<[^>]+>', ' ', html_content[pos:close_pos]))
                lines = [l for l in raw.split('\n') if len(l.strip()) > 30]
                print("  -> Fallback text (lines >30): %d" % len(lines))
                print("  -> Predvidany opener_text (prvnich 400): " + ' '.join(lines[:2])[:400] if lines else "")

    # Simulovat KROK 2: Najit articleBody div
    print("\n=== KROK 2: Najit div s itemprop='articleBody' ===")
    body_matches = []
    for m in _re.finditer(r'<(?:div|section)[^>]*>', html_content):
        tag_content = m.group()
        itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', tag_content, _re.IGNORECASE)
        if 'articlebody' in [ip.lower() for ip in itemprops]:
            body_matches.append((m.start(), m.end(), tag_content[:150]))
    
    print("Nalezeno %d articleBody div tagů:" % len(body_matches))
    for pos, end, text in body_matches:
        close_pos = find_matching_close(html_content, end)
        if close_pos is not None:
            section_len = close_pos - pos
            print("  Pozice start=%d, end=%d" % (pos, end))
            print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))
            paras = _re.findall(r'<p[^>]*>(.*?)</p>', html_content[pos:close_pos], _re.DOTALL)
            print("  -> Nalezeno %d <p> tagů" % len(paras))

    # Fallback hledani articleBody po openeru
    if not body_matches and opener_matches:
        print("\n=== FALLBACK: Hledat itemprop='articleBody' PO openeru ===")
        after_opener = html_content[opener_matches[0][1]:]
        fallback_matches = []
        for m in _re.finditer(r'<(?:div|section)[^>]*>', after_opener):
            itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', m.group(), _re.IGNORECASE)
            if 'articlebody' in itemprops:
                fallback_matches.append((m.start() + opener_matches[0][1], m.end(), m.group()[:150]))
        print("Nalezeno %d articleBody div tagů po openeru:" % len(fallback_matches))
        for pos, end, text in fallback_matches:
            close_pos = find_matching_close(html_content, end)
            if close_pos is not None:
                section_len = close_pos - pos
                print("  Pozice start=%d, end=%d (relative: +%d)" % (pos, end, close_pos))
                paras = _re.findall(r'<p[^>]*>(.*?)</p>', html_content[pos:close_pos], _re.DOTALL)
                print("  -> Nalezeno %d <p> tagů" % len(paras))

    # === KROK 3: Zkusit najít co je mezi opener a articleBody ===
    print("\n=== ANALÝZA HTML struktury v oblasti itemprop ===")
    all_itemprop_divs = []
    for m in _re.finditer(r'<div[^>]+itemprop=["\']([^"\']+)"[^>]*/?>', html_content, _re.IGNORECASE):
        ip = m.group(1)
        pos = m.start()
        end = m.end()
        
        # Najit odpovidajici closing tag pro tento div
        close_pos = find_matching_close(html_content, end)
        
        if close_pos is not None:
            section_len = close_pos - pos
            print("  div itemprop='%s' na pozici %d-%d (sekce %d znaků)" % (ip, pos, end, section_len))
            
            # Ukázat prvnich 200 a poslednich 100 znaků sekce
            text = html_content[pos:close_pos]
            print("    Uzvratny text (prvni 300): " + _re.sub(r'<[^>]+>', ' ', text[:300])[:300])
            
            # Zkusit najít opener specifikum
            if ip.lower() == 'description':
                print("    ^^^^ TOTO JE OPENER!")
                paras = _re.findall(r'<p[^>]*>(.*?)</p>', text, _re.DOTALL)
                clean_paras = [_clean_text(_re.sub(r'<[^>]+>', ' ', p)) for p in paras]
                print("    Paragraphy v openeru: %d" % len(clean_paras))
                for c in clean_paras[:2]:
                    print("      " + (c or "")[:200])

            # Zkusit najít articleBody specifikum
            if ip.lower() == 'articlebody':
                print("    ^^^^ TOTO JE ARTICLEBODY!")


def _clean_text(text):
    """Odstraní Unicode whitespace z textu."""
    return "".join(ch for ch in text if not ('\t\n\r' <= ch <= '\x20')).strip()


if __name__ == "__main__":
    main()
