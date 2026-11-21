# -*- coding: utf-8 -*-
"""Diagnostika - najdeme opener a articleBody divy v HTML."""

import re as _re
import urllib.request


def main():
    url = "https://www.idnes.cz/zpravy/domaci/tornado-hodoninsko-chmu-pocasi-boure.A210624_224841_domaci_vlc"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; SfVOST-Scraper/1.0)"})
    with urllib.request.urlopen(req, timeout=30) as response:
        html_bytes = response.read()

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

    print("=== HLEDAT VSECHNY div tagy s itemprop ===")
    # Najít vsechny div tagy
    all_divs = list(_re.finditer(r'<div[^>]*>', html_content))
    print("Celkem div tagů: %d" % len(all_divs))

    # Hledat itemprop="description" v jakémkoliv divu (ne jen opener)
    desc_matches = []
    for m in all_divs:
        itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', m.group(), _re.IGNORECASE)
        if 'description' in [ip.lower() for ip in itemprops]:
            desc_matches.append((m.start(), m.end(), m.group()[:200]))

    print("\n=== divy s itemprop='description': %d ===" % len(desc_matches))
    for pos, end, text in desc_matches:
        close_pos = _find_matching_close(html_content, end)
        if close_pos is not None:
            section_len = close_pos - pos
            print("  Pozice start=%d, end=%d (tag content: %s)" % (pos, end, text[:100]))
            print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))
            # Text z sekce - čistý
            raw = _re.sub(r'<[^>]+>', ' ', html_content[pos:close_pos])
            clean = ''.join(ch for ch in raw if not ('\t\n\r' <= ch <= '\x20')).strip()
            print("  -> Čistý text (%d znaků):" % len(clean))
            print("    " + clean[:400])

    # Hledat itemprop="articleBody" v jakémkoliv divu (ne jen article)
    body_matches = []
    for m in all_divs:
        itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', m.group(), _re.IGNORECASE)
        if 'articlebody' in [ip.lower() for ip in itemprops]:
            body_matches.append((m.start(), m.end(), m.group()[:200]))

    print("\n=== divy s itemprop='articleBody': %d ===" % len(body_matches))
    for pos, end, text in body_matches:
        close_pos = _find_matching_close(html_content, end)
        if close_pos is not None:
            section_len = close_pos - pos
            print("  Pozice start=%d, end=%d (tag content: %s)" % (pos, end, text[:100]))
            print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))
            # Text z sekce - čistý
            raw = _re.sub(r'<[^>]+>', ' ', html_content[pos:close_pos])
            clean = ''.join(ch for ch in raw if not ('\t\n\r' <= ch <= '\x20')).strip()
            print("  -> Čistý text (%d znaků):" % len(clean))
            print("    " + clean[:400])

    # Fallback: hledat itemprop="articleBody" po openeru (nebo po posledním description)
    if not body_matches and desc_matches:
        print("\n=== FALLBACK: Hledat articleBody PO poslednim description ===")
        after_opener = html_content[desc_matches[-1][1]:]
        found_fallback_body = False
        for m in _re.finditer(r'<div[^>]*>', after_opener):
            itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', m.group(), _re.IGNORECASE)
            if 'articlebody' in [ip.lower() for ip in itemprops]:
                abs_pos = m.start() + desc_matches[-1][1]
                close_pos = _find_matching_close(html_content, m.end())
                if close_pos is not None:
                    section_len = close_pos - abs_pos
                    print("  Nalezeno articleBody po openeru!")
                    print("  Pozice start=%d, end=%d (tag content: %s)" % (abs_pos, m.end(), m.group()[:100]))
                    print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))
                    
                    # Text z sekce - čistý
                    raw = _re.sub(r'<[^>]+>', ' ', html_content[abs_pos:close_pos])
                    clean = ''.join(ch for ch in raw if not ('\t\n\r' <= ch <= '\x20')).strip()
                    print("  -> Čistý text (%d znaků):" % len(clean))
                    print("    " + clean[:400])
                    
                    # Paragrapy
                    paras = _re.findall(r'<p[^>]*>(.*?)</p>', html_content[abs_pos:close_pos], _re.DOTALL)
                    print("  -> Nalezeno %d <p> tagů" % len(paras))
                found_fallback_body = True
                break
        
        if not found_fallback_body:
            print("  articleBody po openeru NE nalezen!")

    # === Zkusit najít jakýkoliv div s itemprop="description" nebo itemprop="articleBody" bez regex omezení ===
    print("\n=== Rychlé vyhledání itemprop v HTML (všechny) ===")
    all_itemprop = _re.findall(r'itemprop=["\']([^"\']+)["\']', html_content, _re.IGNORECASE)
    unique_items = set(all_itemprop)
    for ip in sorted(unique_items):
        count = all_itemprop.count(ip)
        print("  itemprop='%s': %sx" % (ip, count))

    # Zkusit najít div s itemprop="description" nebo itemprop="articleBody"
    description_divs = _re.findall(r'<div[^>]*itemprop=["\']([^"\']+)["\'][^>]*/?>', html_content, _re.IGNORECASE)
    articlebody_divs = _re.findall(r'<div[^>]*itemprop=["\']([^"\']+)["\'][^>]*/?>', html_content, _re.IGNORECASE)
    
    # Širší hledání - itemprop v libovolném atributu divu (ne nutně přímo itemprop=...)
    all_divs_with_itemprop = _re.findall(r'<div[^>]*(?:itemprop=["\']([^"\']+)"[^>]*)?</div>', html_content, _re.IGNORECASE | _re.DOTALL)
    
    if not all_divs_with_itemprop:
        # Zkusit najít itemprop v libovolném divu
        for m in _re.finditer(r'<div[^>]*>', html_content):
            itemprops = _re.findall(r'itemprop=["\']([^"\']+)["\']', m.group(), _re.IGNORECASE)
            if 'description' in [ip.lower() for ip in itemprops] or 'articlebody' in [ip.lower() for ip in itemprops]:
                print("  Nalezen div s itemprop: %s" % ', '.join([ip.lower() for ip in itemprops]))

def _find_matching_close(html, open_tag_start):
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


if __name__ == "__main__":
    main()
