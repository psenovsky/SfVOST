# -*- coding: utf-8 -*-
"""Diagnostika - co vraci _extract_iDnes_sections a PROCO."""

import re as _re
import urllib.request


def main():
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
    # Odfiltrovat scripty a style (stejny jako _extract_iDnes_sections)
    html_clean = _re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=_re.IGNORECASE | _re.DOTALL)
    html_clean = _re.sub(r'<style[^>]*>.*?</style>', '', html_clean, flags=_re.IGNORECASE | _re.DOTALL)

    print("=== Krok 1: Najit opener_open_match ===")
    
    # Regex z html_parser.py line 352
    for m in _re.finditer(r'<(?:div|section)[^>]*>', html_clean):
        tag_content = m.group()
        
        def is_opener(tag):
            clean = tag.lower().replace(' ', '')
            itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', clean, _re.IGNORECASE)
            if 'description' in itemprops and 'articlebody' not in itemprops:
                return True
            classes = _re.findall(r'class=["\']([^"\']*)["\']', tag, _re.IGNORECASE)
            for cls in classes:
                if 'opener' in cls.lower():
                    return True
            return False
        
        if is_opener(tag_content):
            print("FOUND opener! pos=%d end=%d tag=%s" % (m.start(), m.end(), tag_content[:150]))
            
            # Find matching close using _find_matching_close logic
            def find_close(html, start):
                abs_depth = 0
                for i in range(start):
                    if html[i] == '<':
                        end_gt = html.find('>', i)
                        if end_gt != -1:
                            tc = html[i:end_gt+1].lower()
                            if not tc.startswith('<!--') and (tc.startswith('<div') or tc == '</div>'):
                                if tc.startswith('<div'): abs_depth += 1
                                elif tc == '</div>': abs_depth -= 1
                
                target_depth = abs_depth
                depth = abs_depth
                for i in range(start, len(html)):
                    if html[i] == '<':
                        end_gt = html.find('>', i)
                        if end_gt != -1:
                            tc = html[i:end_gt+1].lower()
                            if not tc.startswith('<!--') and (tc.startswith('<div') or tc == '</div>'):
                                if tc.startswith('<div'): depth += 1
                                elif tc == '</div>':
                                    depth -= 1
                                    if depth <= target_depth: return end_gt + 1
                
                for i in range(start, len(html)):
                    if html[i:i+4] == '</div>':
                        return i + 6
                return None
            
            close_pos = find_close(html_clean, m.end())
            
            print("    closing at pos %d" % (close_pos or "NONE"))
            if close_pos is not None:
                section_len = close_pos - m.start()
                # Extrahovat text z p tagů v sekci
                paras = _re.findall(r'<p[^>]*>(.*?)</p>', html_clean[m.start():close_pos], _re.DOTALL)
                parts = []
                for sp in paras:
                    clean_p = ''.join(ch for ch in _re.sub(r'<[^>]+>', ' ', sp).strip() if not ('\t\n\r' <= ch <= '\x20')).strip()
                    if len(clean_p) > 30 and not any(kw in (clean_p + ' ').lower()[:100] for kw in ['reklama', 'souhlas']):
                        parts.append(clean_p)
                
                print("    Nalezeno %d <p> tagů, po filtrovani %d paragraphs" % (len(paras), len(parts)))
                if parts:
                    opener_text = ''.join(parts).strip()
                    print("    OPENER_TEXT (%d znaků):" % len(opener_text))
                    print("      " + (opener_text or "")[:500])

    if not is_opener_found := any(_re.search(r'<(?:div|section)[^>]*>', html_clean) for _ in [None]):
        # Znovu zkusit najít - zkusit bez regex omezeni na div opening tag
        print("  (zkontrolujeme ještě jiný pattern)")

    # Pokud nebyl nalezen opener, zkusit hledat přímo itemprop="description" v jakémkoliv opening tagu
    print("\n=== Krok 2: Hledat itemprop=\"description\" nebo \"articleBody\" v jakémkoliv opening tagu ===")
    
    # Regex z html_parser.py line 391-394
    body_matches = []
    for m in _re.finditer(r'<(?:div|section)[^>]*>', html_clean):
        itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', m.group(), _re.IGNORECASE)
        if 'articlebody' in [ip.lower() for ip in itemprops]:
            body_matches.append((m.start(), m.end()))

    print("Nalezeno %d articleBody div tagů" % len(body_matches))

    # Fallback z openeru (line 397-412)
    if not body_matches:
        print("\n=== FALLBACK: Hledat po openeru ===")
        # Potřebujeme znát opener_open_match
        # Zkusit najít co je blízko slova "description" v itemprop
        for m in _re.finditer(r'itemprop=["\']([^"\']+)["\'][^>]*>', html_clean, _re.IGNORECASE):
            ip = m.group(1)
            if ip.lower() == 'description':
                pos = m.start()
                end = m.end()
                close_pos = find_close(html_clean, end)
                print("  description tag na pozici %d-%d (close=%s)" % (pos, end, close_pos or "NONE"))
        
        # Zkusit najít itemprop="description" v jakémkoliv opening tagu
        for m in _re.finditer(r'<[^>]+itemprop=["\']([^"\']+)["\'][^>]*/?>', html_clean, _re.IGNORECASE):
            ip = m.group(1)
            if ip.lower() == 'description':
                pos = m.start()
                end = m.end()
                print("  description opening at %d-%d: %s" % (pos, end, html_clean[pos:end][:200]))

    # === Konečný výsledek simulace _extract_iDnes_sections ===
    opener_text = ""
    body_text = ""
    
    if not opener_text and not body_text:
        print("\n=== SIMULACE VÝSLEDKU _extract_iDnes_sections ===")
        combined_parts = [p for p in [opener_text, body_text] if p.strip()]
        print("combined_parts = %s" % (combined_parts or "[]"))
        
        if len(combined_parts) >= 2:
            final_result = ''.join(_re.sub(r'<[^>]+>', ' ', part).strip() for part in combined_parts).replace('&amp;', '&')
        elif combined_parts and len(combined_parts[0]) > 30:
            final_result = ''.join(_re.sub(r'<[^>]+>', ' ', combined_parts[0]).strip()).replace('&amp;', '&')
        else:
            print("  -> Žádné části nalezeny, vrátí strip_html(html_clean).replace('...')")
            # Vrátit strip HTML z celého obsahu
            final_result = _clean_text(_re.sub(r'<[^>]+>', ' ', html_clean)).replace('&amp;', '&')

        print("  FINAL RESULT (%d znaků):" % len(final_result))
        print("    " + (final_result or "")[:800])


def _clean_text(text):
    """Odstraní Unicode whitespace z textu."""
    return "".join(ch for ch in text if not ('\t\n\r' <= ch <= '\x20')).strip()


if __name__ == "__main__":
    main()
