#!/usr/bin/env python3
"""Tek dosyalık bir blog yazısını (HTML) siteye ekler.

Kullanım:
    python3 tools/yazi-ekle.py /Users/umutsarp/utku/bloglar/yazilar/2026-11-07-paraguay-ueno-krizi.html --kapak Noboa

Kaynak dosyaya dokunmaz. Yaptıkları:
  - _posts/YYYY-AA-GG-slug.html dosyasını yazar. Başlık, özet, etiket, okuma süresi ve
    kaynak sayısı yazının kendisinden okunur; blog listesi, ana sayfa ve RSS buradan beslenir.
  - Sayfaya gömülü (base64) görselleri blog/assets/slug/ klasörüne ayrı dosya olarak çıkarır.
  - <head>'e canonical adres, paylaşım önizlemesi (og:image) ve RSS linki ekler.
  - En üste siteye dönüş şeridi koyar, alt bilgideki blog adını site linkleriyle değiştirir.
  - Meta satırının başına yazarın adını, kaynaklardan önce de yazar kutusunu (ad, LinkedIn,
    ana sayfa ve tüm yazılar linki; tanıtım metni yok) ekler.
  - --pg verilirse Hallet İK P&G denemesi kutusunu ekler: ilk bölümden sonra bir yer tutucu,
    stil ve betik (assets/halletik-pg/). Bilgisayarda kutu sağ sütunda, Sözlük'ün altında görünür.
    Kutu yalnızca işe alım ya da kariyerle ilgili yazılara konur; diğer yazılarda --pg verilmez.
  - Yazıda taslak kutusu (author-note / TASLAK) kalmışsa hiçbir şey yazmadan durur.

--kapak: paylaşım önizlemesinde kullanılacak görsel. Görselin alt metninden bir kelime
         (ör. "Noboa") ya da sayfadaki sırası (1'den başlar). Varsayılan: ilk görsel.
--pg:    Hallet İK P&G denemesi kutusunu ekler. Varsayılan: kutu yok.
"""
import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path

SITE = "https://utkucengizacar.net"
ROOT = Path(__file__).resolve().parent.parent
EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}

SITE_BAR_CSS = """
  /* Siteye dönüş şeridi (tools/yazi-ekle.py ekler) */
  .site-bar { border-bottom: 1px solid var(--line, #dccbb0); font-family: var(--font-sans, system-ui, sans-serif); font-size: .82rem; }
  .site-bar .col { display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding: .8rem 0; }
  .site-bar a { color: var(--ink-2, #5c4636); text-decoration: none; }
  .site-bar a:hover, .site-bar a:focus-visible { color: var(--konyak, #9a4a2e); }
  .site-bar .site-mark { color: var(--ink, #2b1d16); font-weight: 600; letter-spacing: .08em; }

  /* Yazar satırı ve yazar kutusu (tools/yazi-ekle.py ekler) */
  .meta .yazar { color: var(--ink, #2b1d16); font-weight: 600; text-decoration: none; }
  .meta .yazar:hover, .meta .yazar:focus-visible { color: var(--konyak, #9a4a2e); text-decoration: underline; }
  .yazar-kutusu { max-width: var(--text, 45rem); margin: 3.25rem 0 2.5rem; padding: 1.15rem 1.25rem 1.05rem; background: var(--paper, #fbf7f0); border: 1px solid var(--line, #dccbb0); border-left: 4px solid var(--konyak, #9a4a2e); }
  .yazar-kutusu .yazar-etiket { margin: 0 0 .2rem; font-family: var(--font-sans, system-ui, sans-serif); font-size: .72rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--konyak, #9a4a2e); }
  .yazar-kutusu .yazar-ad { margin: 0 0 .35rem; font-family: var(--font-serif, Georgia, serif); font-size: 1.3rem; font-weight: 700; line-height: 1.25; }
  .yazar-kutusu .yazar-ad a { color: var(--ink, #2b1d16); text-decoration: none; }
  .yazar-kutusu .yazar-ad a:hover, .yazar-kutusu .yazar-ad a:focus-visible { color: var(--konyak, #9a4a2e); }
  .yazar-kutusu .yazar-linkler { margin: 0; font-family: var(--font-sans, system-ui, sans-serif); font-size: .86rem; }
  .yazar-kutusu .yazar-linkler a { color: var(--lacivert, #1f3a5f); font-weight: 600; }
"""

# Yazar kutusu yalnızca ad ve bağlantılardan oluşur; tanıtım metni yok (Utku'nun isteği, 16 Kasım 2026).
YAZAR_ADI = "Utku Cengiz Acar"
YAZAR_LINKEDIN = "https://www.linkedin.com/in/utkucengizacar/"

YAZAR_SATIRI = f'<a class="yazar" href="/" rel="author">{YAZAR_ADI}</a> · '

YAZAR_KUTUSU = f"""
<aside class="yazar-kutusu" aria-label="Yazar hakkında">
  <p class="yazar-etiket">Yazan</p>
  <p class="yazar-ad"><a href="/" rel="author">{YAZAR_ADI}</a></p>
  <p class="yazar-linkler"><a href="{YAZAR_LINKEDIN}" target="_blank" rel="noopener">LinkedIn</a> · <a href="/">Kişisel sayfa ve CV</a> · <a href="/blog/">Tüm yazılar</a></p>
</aside>
"""

SITE_BAR_HTML = """
<nav class="site-bar" aria-label="Site">
  <div class="layout"><div class="col">
    <a class="site-mark" href="/">U.C.A.</a>
    <a href="/blog/">Tüm yazılar</a>
  </div></div>
</nav>
"""


PG_BOX_CSS = '<link rel="stylesheet" href="/assets/halletik-pg/kutu.css">'
PG_BOX_SPOT = '<div id="halletik-pg-yer"></div>'
PG_BOX_JS = '<script src="/assets/halletik-pg/kutu.js" defer data-kaynak="https://www.halletik.com"></script>'


def fail(msg):
    sys.exit(f"Durdu: {msg}")


def add_pg_box(s):
    """Hallet İK P&G denemesi kutusu: yer tutucu <main>'deki ilk bölümün arkasına
    (bölüm yoksa </main>'in önüne; yazıda zaten varsa yerinde kalır), stil <head>'e,
    betik </body>'nin önüne. Zaten olanı ikinci kez eklemez."""
    if 'id="halletik-pg-yer"' not in s:
        main = s.find("<main")
        if main < 0:
            fail("<main> bulunamadı (P&G kutusunun yeri)")
        main_end = s.find("</main>", main)
        if main_end < 0:
            fail("</main> bulunamadı")
        section_end = s.find("</section>", main, main_end)
        at = section_end + len("</section>") if section_end >= 0 else main_end
        s = s[:at] + "\n" + PG_BOX_SPOT + "\n" + s[at:]
    if s.count("</head>") != 1 or s.count("</body>") != 1:
        fail("</head> ya da </body> bulunamadı")
    if "halletik-pg/kutu.css" not in s:
        s = s.replace("</head>", PG_BOX_CSS + "\n</head>")
    if "halletik-pg/kutu.js" not in s:
        s = s.replace("</body>", PG_BOX_JS + "\n</body>")
    return s


def add_author(s):
    """Yazar satırı meta satırının başına, yazar kutusu kaynaklar bölümünün önüne
    (kaynaklar yoksa </main>'in önüne). Zaten varsa ikinci kez eklemez."""
    if 'class="yazar-kutusu"' in s:
        return s
    if s.count('<div class="meta">') != 1:
        fail('<div class="meta"> tam bir kez bulunmalı (yazar satırının yeri)')
    s = s.replace('<div class="meta">', '<div class="meta">' + YAZAR_SATIRI, 1)
    m = re.search(r'<section class="sources"', s)
    at = m.start() if m else s.find("</main>")
    if at < 0:
        fail("kaynaklar bölümü ya da </main> bulunamadı (yazar kutusunun yeri)")
    return s[:at] + YAZAR_KUTUSU.strip() + "\n\n  " + s[at:]


def text_of(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def first(pattern, s, what):
    m = re.search(pattern, s, re.S)
    if not m:
        fail(f"{what} bulunamadı")
    return m.group(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kaynak", help="bloglar/yazilar içindeki YYYY-AA-GG-kisa-baslik.html dosyası")
    ap.add_argument("--kapak", default="1", help="paylaşım görseli: alt metninden bir kelime ya da sırası (varsayılan: 1)")
    ap.add_argument("--pg", action="store_true", help="Hallet İK P&G denemesi kutusunu ekle (yalnızca işe alım ya da kariyer yazıları)")
    args = ap.parse_args()

    src = Path(args.kaynak).expanduser()
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-([a-z0-9-]+)\.html", src.name)
    if not m:
        fail("dosya adı YYYY-AA-GG-kisa-baslik.html biçiminde olmalı (küçük harf, Türkçe karakter yok)")
    date, slug = m.groups()
    s = src.read_text(encoding="utf-8")

    if re.search(r'class="author-note"|<!--\s*TASLAK', s):
        fail("yazıda taslak kutusu var (author-note / TASLAK). Önce doldur ya da sil.")
    if "{% endraw %}" in s:
        fail("yazıda '{% endraw %}' metni var, Jekyll bunu işleyemez")

    title = text_of(first(r"<title>(.*?)</title>", s, "<title>"))
    description = html.unescape(first(r'<meta name="description" content="([^"]*)"', s, "meta description"))
    meta_line = text_of(first(r'<div class="meta">(.*?)</div>', s, "meta satırı (… dk okuma)"))
    kicker_m = re.search(r'<div class="kicker">(.*?)</div>', s, re.S)
    kicker = text_of(kicker_m.group(1)) if kicker_m else None
    okuma_m = re.search(r"(\d+)\s*dk okuma", meta_line)
    if not okuma_m:
        fail(f"meta satırında okuma süresi yok: {meta_line!r}")
    kaynak_m = re.search(r"(\d+)\s*kaynak", meta_line)

    # Gömülü görselleri ayrı dosyalara çıkar
    asset_dir = ROOT / "blog" / "assets" / slug
    asset_dir.mkdir(parents=True, exist_ok=True)
    for old in asset_dir.glob("gorsel-*"):
        old.unlink()
    images = []

    def extract(mo):
        ext = EXT[mo.group(1)]
        name = f"gorsel-{len(images) + 1}.{ext}"
        (asset_dir / name).write_bytes(base64.b64decode(re.sub(r"\s+", "", mo.group(2))))
        images.append(f"/blog/assets/{slug}/{name}")
        return images[-1]

    before = len(s.encode("utf-8"))
    s = re.sub(r"data:(image/(?:jpeg|png|webp|gif));base64,([A-Za-z0-9+/=\s]+)", extract, s)

    def attr(tag, name):
        m = re.search(rf'\s{name}="([^"]*)"', tag)
        return m.group(1) if m else None

    cover, cover_tag = None, None
    if images:
        img_tags = [t for t in re.findall(r"<img\b[^>]*>", s) if attr(t, "src") in images]
        if args.kapak.isdigit():
            n = int(args.kapak)
            if not 1 <= n <= len(images):
                fail(f"--kapak 1 ile {len(images)} arasında olmalı")
            cover = images[n - 1]
            cover_tag = next((t for t in img_tags if attr(t, "src") == cover), None)
        else:
            for tag in img_tags:
                if args.kapak.casefold() in (attr(tag, "alt") or "").casefold():
                    cover, cover_tag = attr(tag, "src"), tag
                    break
            if not cover:
                fail(f"alt metninde '{args.kapak}' geçen bir görsel yok")

    # <title> ve <head> eklemeleri
    s = re.sub(r"<title>(.*?)</title>", lambda mo: f"<title>{mo.group(1)} · Utku Cengiz Acar</title>", s, count=1, flags=re.S)
    url = f"{SITE}/blog/{slug}/"
    published = f"{date}T00:00:00+03:00"
    head = [
        f'<link rel="canonical" href="{url}">',
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">',
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
        f'<meta property="og:url" content="{url}">',
        '<meta property="og:site_name" content="Utku Cengiz Acar">',
        f'<meta property="article:published_time" content="{published}">',
        '<meta property="article:author" content="https://utkucengizacar.net/">',
        '<link rel="alternate" type="application/atom+xml" title="Utku Cengiz Acar · Blog" href="/blog/feed.xml">',
    ]
    if cover:
        head.append(f'<meta property="og:image" content="{SITE}{cover}">')
        for prop, name in (("width", "width"), ("height", "height"), ("alt", "alt")):
            value = attr(cover_tag, name) if cover_tag else None
            if value:
                head.append(f'<meta property="og:image:{prop}" content="{value}">')
        head.append('<meta name="twitter:card" content="summary_large_image">')

    # Google için yapılandırılmış veri (BlogPosting)
    ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": title,
        "description": description,
        "datePublished": published,
        "dateModified": published,
        "inLanguage": "tr",
        "url": url,
        "mainEntityOfPage": url,
        "author": {"@type": "Person", "name": "Utku Cengiz Acar", "url": f"{SITE}/"},
    }
    if cover:
        ld["image"] = f"{SITE}{cover}"
    if kicker:
        ld["articleSection"] = kicker
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    head.append(f'<script type="application/ld+json">{ld_json}</script>')
    head_html = "\n".join(head) + f"\n<style>{SITE_BAR_CSS}</style>\n"
    if s.count("</head>") != 1:
        fail("</head> bulunamadı")
    s = s.replace("</head>", head_html + "</head>")

    # Siteye dönüş şeridi
    s, n = re.subn(r"(<body[^>]*>)", lambda mo: mo.group(1) + "\n" + SITE_BAR_HTML, s, count=1)
    if n != 1:
        fail("<body> bulunamadı")

    # Alt bilgi: blog adı yerine site linkleri
    def footer(mo):
        rest = re.sub(r"^\s*Hamle\s*·\s*", "", mo.group(2))
        links = '<a href="/blog/">Tüm yazılar</a> · <a href="/">Utku Cengiz Acar</a>'
        return mo.group(1) + links + (f" · {rest}" if rest else "") + mo.group(3)

    s = re.sub(r'(<footer>.*?<div class="col">)(.*?)(</div>)', footer, s, count=1, flags=re.S)

    s = add_author(s)

    if args.pg:
        s = add_pg_box(s)
    else:
        s = s.replace(PG_BOX_SPOT, "")  # kaynakta yer tutucu kalmışsa boş kutu bırakmasın

    # Jekyll front matter; içerik {% raw %} içinde, Liquid dokunmasın
    fm = {
        "layout": "none",
        "title": title,
        "description": description,
        "kicker": kicker,
        "okuma": int(okuma_m.group(1)),
        "kaynak": int(kaynak_m.group(1)) if kaynak_m else None,
        "image": cover,
        "excerpt_separator": "",
    }
    lines = ["---"]
    for key, value in fm.items():
        if value is not None:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    out = "\n".join(lines) + "\n{% raw %}" + s + "{% endraw %}\n"

    post_path = ROOT / "_posts" / src.name
    post_path.parent.mkdir(exist_ok=True)
    post_path.write_text(out, encoding="utf-8")

    after = len(s.encode("utf-8"))
    print(f"Yazı:     {post_path.relative_to(ROOT)}")
    print(f"Adres:    {url}")
    print(f"Başlık:   {title}")
    print(f"Etiket:   {kicker} · {fm['okuma']} dk okuma · {fm['kaynak']} kaynak")
    print(f"Görseller: {len(images)} dosya → blog/assets/{slug}/ (kapak: {cover})")
    print(f"P&G kutusu: {'var' if args.pg else 'yok'}")
    print(f"Sayfa boyutu: {before // 1024} KB → {after // 1024} KB")


if __name__ == "__main__":
    main()
