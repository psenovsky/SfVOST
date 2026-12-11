# -*- coding: utf-8 -*-

"""Parsing HTML – extrakce titulků a textového obsahu z HTML článků."""

from builtins import print

import bs4 as _bs4
import re as _re


from src.newton_one.models import UNICODE_WHITESPACE


def _clean_text(text):
    """Odstraní Unicode whitespace z textu."""
    return "".join(ch for ch in text if ch not in UNICODE_WHITESPACE).strip()


def _decode_html_entities(text):
    """Dekoduje HTML entity reference (&#NNN; &#xHHH; &name;) na skutečné znaky."""
    import html as _html_module
    return _html_module.unescape(text)


def _remove_binary_garble(html):
    """Odstraní binární šum z HTML (kontrolní znaky < 0x20, kromě \t\n\r)."""
    return _re.sub(r'[\x00-\x1f]', '', html)


def _strip_residual_html(text):
    """
    Odstraní z textu uzlu zbytky HTML značek a entit.

    Některé staré weby (např. archiv rozhlasu) ukládají do textového uzlu
    vnořené značky jako obyčejný text. get_text() je proto neodstraní – musíme
    je vyčistit sami, ještě než se text vrátí z site-specific strategie.
    """
    if not text:
        return text
    # Nejdřív dekódovat entity (&lt;br&gt;, &nbsp;, &amp;, ...) – v CDATA
    # jsou značky uložené právě takhle a bez dekódování by je regex neviděl.
    text = _decode_html_entities(text)
    # Odstranit celé bloky <style>/<script> včetně obsahu. V CDATA se chovají
    # jako text, takže get_text() je nechá a uvnitř by zůstalo CSS/JS.
    text = _re.sub(
        r'<(style|script)\b[^>]*>.*?</\1\s*>',
        ' ',
        text,
        flags=_re.IGNORECASE | _re.DOTALL,
    )
    # Také neuzavřené / osiřelé bloky (např. ukrácený CDATA obsah)
    text = _re.sub(r'<(style|script)\b[^>]*>', ' ', text, flags=_re.IGNORECASE)
    # Odstranit HTML komentáře (i v CDATA, kde mohou chybět uzavírací -->)
    text = _re.sub(r'<!--.*?-->', ' ', text, flags=_re.DOTALL)
    text = _re.sub(r'<!--[^\n>]*', ' ', text)
    # Odstranit zbylé značky (<br />, <p>, <a href="...">, ...)
    text = _re.sub(r'<[^>]+>', ' ', text)
    # Případné dvojitě zakódované entity (&amp;nbsp;) dekódujeme ještě jednou
    text = _decode_html_entities(text)
    # Odstranit Unicode whitespace (nbsp, thin space, ...) a sjednotit mezery
    text = ''.join(ch for ch in text if ch not in UNICODE_WHITESPACE)
    # Starý rozhlas přilepuje za článek patičku celého webu (uvozenou BOM)
    # a zbytky oddělovačů CDATA -->. Uřízneme je, aby se nedostaly do textu.
    if '\ufeff' in text:
        text = text.split('\ufeff', 1)[0]
    text = text.replace('-->', ' ')
    return _re.sub(r'\s+', ' ', text).strip()


def extract_title(html_content):
    """Extrahuje title z HTML obsahu."""
    # Zkusit <title> tag
    soup = _bs4.BeautifulSoup(html_content, "html.parser")
    title_tag = soup.find("title")
    if title_tag and title_tag.string:
        return _clean_text(title_tag.string)

    # Fallback: meta og:title
    meta = soup.find("meta", attrs={"property": lambda v: v == "og:title"}) or \
           soup.find("meta", property="og:title")
    if meta and meta.get("content"):
        return _clean_text(meta["content"])

    # Fallback: <h1> jako fallback
    h1 = soup.find("h1")
    if h1 and h1.string:
        return _clean_text(h1.string)

    return ""


def _node_text(node):
    """Vrátí vyčištěný text uzlu; None, pokud uzel neexistuje."""
    if node is None:
        return None
    return _strip_residual_html(node.get_text()) or None


def _nodes_text(nodes):
    """Spojí vyčištěné texty uzlů, každý na samostatný řádek."""
    return "\n".join(text for text in (_strip_residual_html(n.get_text()) for n in nodes) if text)


def _join_perex_body(perex_text, body_text):
    """
    Spojí perex a tělo článku; prázdné části vynechá.

    Pojistka: pokud by i po čištění v textu zůstala značka, odstraní ji,
    aby se žádná site-specific větev nemohla vrátit s HTML tagy.
    """
    casti = [cast for cast in (perex_text, body_text) if cast]
    if not casti:
        return None
    vysledek = "\n\n".join(casti)
    if _re.search(r'</?[a-zA-Z][^>]*>', vysledek):
        vysledek = _strip_residual_html(vysledek)
    return vysledek

def extract_body_text(html_content):
    """
    Extrahuje hlavní textový obsah z HTML.

    Postup (v pořadí pokusů – fallback chain):
      1. Odstranit <script> a <style> tagy
      2. Zkusit itemprop (articleBody, description)
      3. Zkusit JSON-LD structured data
      4. Zkusit novinky-style: ogm-content__richContent div
      5. Zkusit <article> tag
      6. Zkusit <main> tag
      7. Filtr paragraphů – pro stránky, kde je text v <p> tagách (rozhlas-style)
      8. Fallback: strhnout HTML tags a vrátit čistý text

    Vrací
    -----
    str
        Čistý text článku, nebo prázdný string pokud nelze extrahovat.
    """
    soup = _bs4.BeautifulSoup(html_content, "html.parser")
    # DEBUG vypsání HTML stránky
    # print(str(soup))
    # exit() #DEBUG

    # iDnes.cz, lidovky.cz
    # meta_tag = soup.find("meta", attrs={"property": "og:site_name", "content": "iDNES.cz"})
    # meta_tag = soup.find("meta", attrs={"property": "og:site_name", "content": "Lidovky.cz"})
    meta_tag = soup.find("meta", property="og:site_name")
    site_name = ""
    if meta_tag:
        site_name = meta_tag.get("content") or ""

    if site_name == "iDNES.cz" or site_name == "Lidovky.cz" or site_name == "Expres.cz" or site_name == "Metro.cz":
        desc_text = _node_text(soup.select_one('div.opener[itemprop="description"]'))
        body_text = _node_text(soup.select_one('div[itemprop="articleBody"]'))
        vysledek = _join_perex_body(desc_text, body_text)
        if vysledek:
            return vysledek

    # český rozhlas (plus.rozhlas.cz)
    # meta_tag = soup.find("meta", attrs={"property": "og:site_name", "content": "Plus"})
    if site_name == "Plus":
        desc_text = _node_text(soup.select_one('div.field.field-perex'))
        body_text = _node_text(soup.select_one('div.field.body'))
        vysledek = _join_perex_body(desc_text, body_text)
        if vysledek:
            return vysledek

    # denník.cz
    if site_name == "www.denik.cz":
        desc_text = _node_text(soup.select_one('p.text-xl.js-article-perex.scroll-mt-24'))
        body_text = _node_text(soup.select_one('div.article-body-blocks.js-article-perex'))
        vysledek = _join_perex_body(desc_text, body_text)
        if vysledek:
            return vysledek

    # eurozpravy.cz
    if site_name == "EuroZprávy.cz":
        body_text = _nodes_text(soup.select('div.b-article-body__text.u-last-m0'))
        if body_text:
            return body_text

    # parlamentnílisty.cz
    if site_name == "parlamentnilisty.cz":
        desc_text = _node_text(soup.select_one('p.brief'))
        body_text = _node_text(soup.select_one('div.article-container'))
        vysledek = _join_perex_body(desc_text, body_text)
        if vysledek:
            return vysledek

    if site_name == "Hospodářské noviny (HN.cz)":
        body_text = _node_text(soup.select_one('div.article-body-part.free-part'))
        if body_text:
            return body_text

    if site_name == "Lupa.cz":
        body_text = _node_text(soup.select_one('div.layout-article-content'))
        if body_text:
            return body_text

    if site_name == "Ekolist.cz" or site_name == "Charita Česká republika":
        body_text = _nodes_text(soup.select('p'))
        if body_text:
            return body_text

    # různé verze ČRo, jeden redakční systém
    if site_name == "Radio Wave" or site_name == "Hradec Králové" or site_name == "Ostrava" or site_name == "Radiožurnál" or site_name == "Karlovy Vary":
        body_node = soup.select_one('div.field.body')
        if body_node is not None:
            # Starý rozhlas vkládá do těla HTML komentáře, které get_text()
            # jinak vrátí jako součást textu článku.
            for comment in list(body_node.find_all(string=lambda s: isinstance(s, _bs4.Comment))):
                comment.extract()
        desc_text = _node_text(soup.select_one('div.field.field-perex'))
        body_text = _node_text(body_node)
        vysledek = _join_perex_body(desc_text, body_text)
        if vysledek:
            return vysledek

    if site_name == "WHAT news - První lifestylové noviny":
        body_text = _node_text(soup.select_one('div.post-content.cf.entry-content.content-spacious'))
        if body_text:
            return body_text

    if site_name == "Viral Svět":
        body_text = _node_text(soup.select_one('div.entry-content'))
        if body_text:
            return body_text

    if site_name == "Ekonomický deník":
        body_text = _node_text(soup.select_one('div.prose.post-content'))
        if body_text:
            return body_text

    if site_name == "oPojištění":
        body_text = _node_text(soup.select_one('div.article-detail'))
        if body_text:
            return body_text

    if site_name == "Podnikatel.cz" or site_name == "Finance.cz":
        body_text = _node_text(soup.select_one('div.detail__article'))
        if body_text:
            return body_text

    if site_name == "Radio Prague International":
        body_text = _node_text(soup.select_one('div.field.body'))
        if body_text:
            return body_text

    if site_name == "Globe24.cz":
        body_text = _node_text(soup.select_one('div.article-body__content.u-font-secondary'))
        if body_text:
            return body_text

    if site_name == "Aktuálně.cz - Víte, co se právě děje":
        body_text = _node_text(soup.select_one('div.article__content'))
        if body_text:
            return body_text

    if site_name == "Život v Česku":
        perex_text = _node_text(soup.select_one('span.article-perex')) or ""
        body_text = _nodes_text(soup.select('p'))
        vysledek = _join_perex_body(perex_text, body_text)
        if vysledek:
            return vysledek

    if site_name == "Svět hospodářství":
        body_text = _node_text(soup.select_one('div.single__content'))
        if body_text:
            return body_text

    if site_name == "hudebniknihovna.cz":
        body_text = _node_text(soup.select_one('div.contentNew'))
        if body_text:
            return body_text

    if site_name == "www.agroportal24h.cz":
        body_text = _node_text(soup.select_one('div.article-body'))
        if body_text:
            return body_text

    if site_name == "BUSINESS DAILY NEWS : BYZNYS NOVINY":
        body_text = _node_text(soup.select_one('div.main-post'))
        if body_text:
            return body_text

    if site_name == "newsbox.cz":
        perex_text = _node_text(soup.select_one('div.articleAnnotation')) or ""
        body_text = _nodes_text(soup.select_one('div.articleContent'))
        vysledek = _join_perex_body(perex_text, body_text)
        if vysledek:
            return vysledek

    if site_name == "Obnovitelně":
        # Next.js/RSC: článek je v JSON payloadu ve <script>, ne v HTML DOM.
        # Hledáme hlavní blogArticle (má perex + content) – další články na stránce
        # (most read, podobné) mají jinou strukturu, takže je nevybereme.
        m = _re.search(
            r'"blogArticle"\s*:\s*\{.*?"id"\s*:\s*\d+.*?"perex"\s*:\s*"((?:\\.|[^"\\])*)".*?"content"\s*:\s*"((?:\\.|[^"\\])*)"',
            html_content,
            _re.S,
        )
        if m:
            try:
                import json as _json_mod
                perex = _json_mod.loads('"' + m.group(1) + '"')
                content_raw = _json_mod.loads('"' + m.group(2) + '"')
                blocks = _json_mod.loads(content_raw)

                def _obnovitelne_block_text(block):
                    btype = block.get("type")
                    if btype in ("paragraph", "h2", "h3", "h4"):
                        parts = []
                        for child in block.get("children", []):
                            if child.get("type") == "link":
                                parts.append("".join(x.get("text", "") for x in child.get("children", [])))
                            else:
                                parts.append(child.get("text", ""))
                        return "".join(parts).strip()
                    if btype == "bulleted-list":
                        items = []
                        for li in block.get("children", []):
                            parts = []
                            for child in li.get("children", []):
                                if child.get("type") == "link":
                                    parts.append("".join(x.get("text", "") for x in child.get("children", [])))
                                else:
                                    parts.append(child.get("text", ""))
                            text = "".join(parts).strip()
                            if text:
                                items.append(text)
                        return "\n".join(items)
                    return ""

                texts = [perex.strip()] if perex and perex.strip() else []
                for block in blocks if isinstance(blocks, list) else []:
                    text = _obnovitelne_block_text(block)
                    if text:
                        texts.append(text)
                body_text = "\n\n".join(texts).strip()
                if body_text:
                    return body_text
            except Exception:
                pass

    if site_name == "WN24.cz":
        body_text = _nodes_text(soup.select('p.wp-block-paragraph'))
        if body_text:
            return body_text

    if site_name == "Frekvence 1":
        body_text = _nodes_text(soup.select('p'))
        if body_text:
            return body_text

    if site_name == "Extra.cz":
        perex_text = _node_text(soup.select_one('div.post--perex'))
        body_node = soup.select_one('div.post__body')
        if body_node is not None:
            # Extra.cz vkládá tělo článku do vnořených <p> tagů; get_text() na
            # rodiči i potomcích by stejný text vrátil vícekrát.
            for sel in [
                '.post--perex', '.post__meta', '.under-perex-1-ad-wrapper',
                '.article-in-post', '.ui-tips-widget-component',
                '.ui-gallery-stripe', '.video-thumbnail-container',
                'script', 'style', 'div.my-3',
            ]:
                for n in body_node.select(sel):
                    n.decompose()
            paras = [p for p in body_node.select('p') if not p.find_parent('p')]
            body_text = _nodes_text(paras)
            vysledek = _join_perex_body(perex_text, body_text)
            if vysledek:
                return vysledek

    if site_name == "stars24.cz":
        perex_text = _node_text(soup.select_one('div.b-article-detail__annotation'))
        body_text = _node_text(soup.select_one('div.b-article-detail__content'))
        vysledek = _join_perex_body(perex_text, body_text)
        if vysledek:
            return vysledek

    if site_name == "TZB-info":
        perex_text = _node_text(soup.select_one('p#perex'))
        body_text = _node_text(soup.select_one('div.ct'))
        vysledek = _join_perex_body(perex_text, body_text)
        if vysledek:
            return vysledek

    if site_name == "CZ24.NEWS":
        body_text = _nodes_text(soup.select('p'))
        if body_text:
            return body_text

    # news-detail__content textpage
    t = soup.find("meta", property="og:url")
    if t:
        url = t.get("content") or ""
        if "mo.gov.cz" in url:
            body_text = _node_text(soup.select_one('div.news-detail__content.textpage'))
            if body_text:
                return body_text
        elif "report.cz" in url:
            meta = soup.find("meta", attrs={"property": "og:description"})
            perex_text = meta["content"] if meta and meta.has_attr("content") else None
            body_text = _nodes_text(soup.select('div.structure-content'))
            vysledek = _join_perex_body(perex_text, body_text)
            if vysledek:
                return vysledek
        elif "pribram.cz" in url:
            body_text = _node_text(soup.select_one('div.clanek_odstavce'))
            if body_text:
                return body_text


    # kurzy.cz
    if soup.select_one('meta[name="author"][content="Kurzy.cz"]'):
        body_text = _node_text(soup.select_one("#zprava"))
        if body_text:
            return body_text

    # CZDEFENCE
    if soup.select_one('meta[name="author"][content="CZDEFENCE"]'):
        body_text = _node_text(soup.select_one("#t"))
        if body_text:
            return body_text

    # refresher.cz
    if soup.select_one('meta[name="author"][content="REFRESHER"]'):
        body_text = _node_text(soup.select_one('div.article__content-area'))
        if body_text:
            return body_text

    # lp-life.cz
    if soup.select_one('meta[property="dc:publisher"][content="LP-Life.cz"]'):
        perex_text = _node_text(soup.select_one('div.article-full__perex'))
        body_text = _node_text(soup.select_one('div.article-full__content'))
        vysledek = _join_perex_body(perex_text, body_text)
        if vysledek:
            return vysledek

    # fxstreet.cz
    if soup.select_one('meta[name="copyright"][content="FXStreet www.fxstreet.cz"]'):
        body_text = _node_text(soup.select_one('div.clsMemo'))
        if body_text:
            return body_text

    # magazín PATRIOT
    if soup.select_one('meta[name="description"][content="Magazín PATRIOT – to nejlepší z našeho kraje!"]'):
        body_text = _node_text(soup.select_one('div.Content'))
        if body_text:
            return body_text

    # Město Šternberk
    if soup.select_one('meta[name="author"][content="Město Šternberk"]'):
        perex_text = _node_text(soup.select_one('p#action-detail'))
        body_text = _node_text(soup.select_one('div.event-text'))
        vysledek = _join_perex_body(perex_text, body_text)
        if vysledek:
            return vysledek

    # ropoznávání podle toho, odkud bere CSS
    link_tag = soup.select_one('link[rel="canonical"]')
    if link_tag and link_tag.has_attr("href"):
        url = link_tag["href"]
        # valasskemezirici.cz
        if "valasskemezirici" in url:
            body_text = _node_text(soup.select_one('div.editor.text-to-speech'))
            if body_text:
                return body_text.replace("\r\n", "")
        if "ctidoma.cz" in url:
            body_text = _nodes_text(soup.select('p'))
            if body_text:
                return body_text

    # Odstranit scripty a style tagy
    for tag in list(soup.find_all(["script", "style"])):
        tag.decompose()

    # TODO po otestování smazat
    # --- Strategie 0: itemprop (iDNES-style) ---
    #for elem in soup.select('[itemprop="articleBody"], [itemprop="description"]'):
    #    text = _clean_text(elem.get_text())
    #    if len(text.strip()) > 100:
    #        return text

    # --- Strategie 0b: JSON-LD structured data (script type="application/ld+json") ---
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            import json as _json_mod
            data = _json_mod.loads(script.string or "")
            for key in ['body', 'articleBody']:
                content_data = data.get(key, {})
                if isinstance(content_data, dict):
                    text = content_data.get('content', '') or content_data.get('htmlContent', '') or ''
                    if text and len(text) > 100:
                        clean_text = _re.sub(r'\s+', ' ', text).strip()
                        return clean_text[:10000]
        except (json.JSONDecodeError, TypeError):
            pass

    # --- Strategie 1: novinky-style – ogm-content__richContent div ---
    rich = soup.select('.g_fp.g_bG') or list(soup.find_all(class_=lambda c: 'ogm' in str(c) if isinstance(c, str) else False))[:1]
    if not rich:
        for el in soup.find_all(attrs={"class": lambda c: "ogm-content__richContent" in str(c)}):
            rich = [el]
            break

    if rich and len(rich[0].get_text()) > 500:
        section = rich[0].get_text()
        speakable_paras = soup.select('.speakable') or list(rich[0].find_all("p"))
        article_text_parts = []
        for sp in speakable_paras:
            text_p = _clean_text(sp.get_text()).strip()
            if len(text_p) > 30 and not any(kw in text_p.lower()[:80] for kw in ['reklama', 'souhlas']):
                article_text_parts.append(text_p)

        if article_text_parts:
            combined = _clean_text(' '.join(article_text_parts))
            combined = _re.sub(r'\s+', ' ', combined).strip()
            combined = _re.sub(r'&[a-z]+;', ' ', combined)
            if len(combined) > 100:
                return combined

    # --- Strategie 2: <article> tag ---
    article_tag = soup.find("article")
    if article_tag and len(article_tag.get_text(strip=True)) > 100:
        text = _clean_text(article_tag.get_text())
        text = _re.sub(r'\s+', ' ', text).strip()
        return text

    # --- Strategie 3: <main> tag ---
    main_tag = soup.find("main")
    if main_tag and len(main_tag.get_text(strip=True)) > 100:
        text = _clean_text(main_tag.get_text())
        text = _re.sub(r'\s+', ' ', text).strip()
        return text

    # --- Strategie 4: Filtr paragraphů (rozhlas-style) ---
    all_paras = soup.find_all("p")
    if len(all_paras) > 5:
        article_paras = []

        for p in all_paras[:12]:
            text_p = _clean_text(p.get_text()).strip()

            if not text_p:
                continue

            first_word = text_p.split()[0].lower() if text_p.split() else ""
            skip_keywords_first = ['menu', 'hlavní menu', 'zavřít menu', 'souhlas', 'cookies']

            # Kontrola prvního slova – pokud odpovídá navigaci/consent, přeskočíme
            if any(kw in first_word for kw in skip_keywords_first):
                continue

            p_lower_full = html_content.lower()

            consent_nav_keywords = ['reklama', 'souhlas', 'cookies', 'banner', 'prihlasit']
            if any(kw in p_lower_full for kw in consent_nav_keywords):
                continue

            # Kontrola: zda obsah <p> vypadá jako navigace (mnoho odkazů)
            link_word_count = len(_re.findall(r'[A-Z][a-záéíýůÁÉÍÝŮáéíýů]+(?:\s+[A-Z][a-záéíýůÁÉÍÝŮáéíýů]+)+', text_p.lower()))
            if link_word_count > 3 and len(text_p) < 500:
                continue

            # Zbývající <p> jsou article texty (musí mít minimální délku)
            if len(text_p) > 20:
                article_paras.append(text_p)

        combined = _clean_text(' '.join(article_paras))
        combined = _re.sub(r'\s+', ' ', combined).strip()
        combined = _decode_html_entities(combined)
        if len(combined) > 100:
            return combined

    # --- Strategie 5: Fallback – body text bez scripts/styles ---
    text = soup.get_text()

    paragraphs = [p.strip() for p in text.split() if len(p) > 20]
    if len(paragraphs) > 10:
        article_text = ' '.join(paragraphs[8:])
        if len(article_text) > 100:
            return _clean_text(article_text)

    # Fallback z OG description (pro paywalled stránky – iDNES, lidovky)
    desc_meta = soup.find("meta", attrs={"property": lambda v: v == "og:description"}) or \
               soup.find("meta", property="og:description")
    if desc_meta and desc_meta.get("content"):
        text = _clean_text(desc_meta["content"])
        text = _decode_html_entities(text)
        text_clean = _re.sub(r'\s+', ' ', text).strip()
        if len(text_clean) > 50:
            return text_clean

    # Poslední fallback: čistý text bez filtru (pro very short articles)
    if soup.get_text(strip=True):
        return _clean_text(soup.get_text())

    return ""
