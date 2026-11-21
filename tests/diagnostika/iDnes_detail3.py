# -*- coding: utf-8 -*-
"""Diagnostika - najdeme opener text v HTML (bez itemprop omezeni)."""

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

    print("=== Hledat slovo 'opener' v HTML ===")
    opener_positions = []
    for m in _re.finditer(r'\bopener\b', html_content, _re.IGNORECASE):
        opener_positions.append((m.start(), m.end()))
    
    if opener_positions:
        print("Nalezeno %d pozic slova 'opener' v HTML:" % len(opener_positions))
        for pos, end in opener_positions:
            context_start = max(0, pos - 80)
            context_end = min(len(html_content), end + 160)
            print("  Pozice %d-%d (kontext):" % (context_start, context_end))
            print("    " + html_content[context_start:context_end][:300])
    else:
        print("Slovo 'opener' NE nalezeno v HTML")

    # Zkusit najít co _extract_iDnes_sections hledá - divy obsahující slovo opener
    print("\n=== Hledat div tagy s 'opener' v textu ===")
    for m in _re.finditer(r'<(?:div|section)[^>]*[^>]*opener[^>]*>', html_content, _re.IGNORECASE):
        pos = m.start()
        end = m.end()
        print("  Tag: %s" % (html_content[pos:end][:200]))
        
        close_pos = _find_matching_close(html_content, end)
        if close_pos is not None:
            section_len = close_pos - pos
            print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))

    # Hledat itemprop="description" bez omezeni na div|section opening tag
    print("\n=== Hledat itemprop='description' v jakémkoliv tagu ===")
    for m in _re.finditer(r'<(?:div|section)[^>]*itemprop=["\']([^"\']+)["\'][^>]*/?>', html_content, _re.IGNORECASE):
        ip = m.group(1)
        if ip.lower() == 'description':
            pos = m.start()
            end = m.end()
            print("  Nalezeno! Pozice %d-%d (tag: %s)" % (pos, end, html_content[pos:end][:200]))
            
            close_pos = _find_matching_close(html_content, end)
            if close_pos is not None:
                section_len = close_pos - pos
                print("  -> closing tag na pozici %d (sekce %d znaků)" % (close_pos, section_len))

    # Zkusit najít itemprop="description" v jakémkoliv tagu (ne jen opening)
    print("\n=== Hledat itemprop='description' v JAKÝMKOLIV tagu ===")
    for m in _re.finditer(r'itemprop=["\']description["\'][^>]*>', html_content, _re.IGNORECASE):
        pos = m.start()
        end = m.end()
        print("  Tag: %s" % (html_content[pos:end][:200]))

    # Zkusit najít itemprop="articleBody" v jakémkoliv tagu
    print("\n=== Hledat itemprop='articleBody' v JAKÝMKOLIV tagu ===")
    for m in _re.finditer(r'itemprop=["\']articleBody["\'][^>]*>', html_content, _re.IGNORECASE):
        pos = m.start()
        end = m.end()
        print("  Tag: %s" % (html_content[pos:end][:200]))

    # Hledat co je mezi opening a closing itemprop="description" tagy
    print("\n=== Hledat div s class='opener' ===")
    for m in _re.finditer(r'class="[^"]*opener[^"]*"', html_content, _re.IGNORECASE):
        pos = m.start()
        end = m.end()
        # Najít odpovídající closing class attribute
        text_before_class = html_content[:pos]
        print("  Class nalezeno na pozici %d-%d: %s" % (pos, end, html_content[pos:end]))

    # Hledat div s itemprop="description" v jakémkoliv tagu (včetně self-closing)
    print("\n=== Všetky tagy s itemprop='description' ===")
    for m in _re.finditer(r'<[^>]*itemprop=["\']description["\'][^>]*/?>', html_content, _re.IGNORECASE):
        pos = m.start()
        end = m.end()
        print("  Tag: %s" % (html_content[pos:end][:200]))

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
