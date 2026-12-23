# -*- coding: utf-8 -*-
"""
단꿈m 자주 묻는 질문 페이지 만들기

구글 시트(웹에 게시한 CSV)를 읽어 완성된 HTML 페이지를 _site 폴더에 만듭니다.
- 페이지 내용이 HTML에 그대로 들어가므로 채널톡 알프(ALF)가 읽을 수 있습니다.
- 외부 라이브러리 없이 파이썬 기본 기능만 사용합니다.

실행:  python build.py
"""
import csv
import html
import io
import json
import os
import re
import shutil
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "_site")
KST = timezone(timedelta(hours=9))

warnings = []


def warn(msg):
    warnings.append(msg)
    print("[주의] " + msg)


def fail(msg):
    print("[오류] " + msg)
    sys.exit(1)


# ---------------------------------------------------------------- 데이터 읽기
def load_config():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def read_csv(source, fallback):
    """source가 주소면 내려받고, 비어 있으면 저장소의 data 파일(fallback)을 씁니다."""
    if source and source.strip().startswith("http"):
        print("시트 불러오는 중: " + source)
        req = urllib.request.Request(source, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode("utf-8-sig")
        if text.lstrip().lower().startswith("<!doctype html") or "<html" in text[:200].lower():
            fail("시트 주소에서 CSV가 아닌 웹 페이지가 내려왔습니다. "
                 "'웹에 게시'에서 형식을 '쉼표로 구분된 값(.csv)'으로 골랐는지 확인해 주세요.")
    else:
        path = os.path.join(ROOT, fallback)
        print("저장소 데이터 사용: " + fallback)
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    rows = list(csv.DictReader(io.StringIO(text)))
    clean = []
    for r in rows:
        clean.append({(k or "").strip(): (v or "").strip() for k, v in r.items()})
    return clean


def to_int(v, default=9999):
    try:
        return int(float(str(v).strip()))
    except (ValueError, TypeError):
        return default


def is_yes(v):
    return str(v).strip().upper() in ("Y", "YES", "O", "예", "TRUE", "1")


def top_rank(v):
    """TOP 칸: 숫자면 그 순위, Y면 숫자 다음 순서, 비어 있으면 None"""
    v = str(v).strip()
    if re.fullmatch(r"\d+(\.0)?", v):
        return int(float(v))
    return 1000 if is_yes(v) else None


def make_slug(text, idx):
    s = re.sub(r"[^a-z0-9-]+", "-", (text or "").strip().lower()).strip("-")
    return s or "c%d" % idx


def load_categories(rows):
    cats = []
    seen = set()
    for i, r in enumerate(sorted(rows, key=lambda r: to_int(r.get("순서"))), start=1):
        name = r.get("분류", "")
        if not name:
            continue
        slug = make_slug(r.get("주소이름"), i)
        while slug in seen:
            slug += "-2"
        seen.add(slug)
        cats.append({"name": name, "slug": slug, "desc": r.get("설명", ""), "order": to_int(r.get("순서")), "items": []})
    return cats


def load_faq(rows, cats):
    by_name = {c["name"]: c for c in cats}
    items, ids = [], set()
    for line_no, r in enumerate(rows, start=2):
        q = r.get("질문", "")
        if not q or r.get("노출", "").strip().upper() == "N":
            continue
        fid = r.get("번호", "").strip()
        if not re.fullmatch(r"\d+", fid or ""):
            warn("%d행: 번호가 비어 있거나 숫자가 아니어서 건너뜁니다 (질문: %s)" % (line_no, q))
            continue
        if fid in ids:
            fail("번호 %s가 두 번 이상 쓰였습니다. 번호는 질문마다 하나씩 달라야 합니다." % fid)
        ids.add(fid)
        cname = r.get("분류", "") or "기타"
        if cname not in by_name:
            warn("'%s' 분류가 분류 탭에 없어 자동으로 추가했습니다." % cname)
            c = {"name": cname, "slug": "c%d" % (len(cats) + 1), "desc": "", "order": 9999, "items": []}
            cats.append(c)
            by_name[cname] = c
        item = {
            "id": fid,
            "q": q,
            "a": r.get("답변", ""),
            "images": [u for u in re.split(r"[\s,]+", r.get("이미지", "")) if u],
            "top": top_rank(r.get("TOP", "")),
            "thumb": r.get("대표이미지", "").strip(),
            "new": is_yes(r.get("NEW", "")),
            "order": to_int(r.get("순서")),
            "updated": r.get("수정일", ""),
            "cat": by_name[cname],
        }
        items.append(item)
        by_name[cname]["items"].append(item)
    for c in cats:
        c["items"].sort(key=lambda x: (x["order"], to_int(x["id"])))
    return items


# ---------------------------------------------------------------- 답변 서식
LINK_MD = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
URL = re.compile(r"(https?://[^\s<]+)")
BOLD = re.compile(r"\*\*(.+?)\*\*")


def inline(text):
    holders = []

    def keep(m):
        holders.append('<a href="%s" target="_blank" rel="noopener">%s</a>'
                       % (html.escape(m.group(2), True), html.escape(m.group(1))))
        return "\x00%d\x00" % (len(holders) - 1)

    text = LINK_MD.sub(keep, text)
    text = html.escape(text, quote=False)
    text = URL.sub(lambda m: '<a href="%s" target="_blank" rel="noopener">%s</a>' % (m.group(1), m.group(1)), text)
    text = BOLD.sub(r"<strong>\1</strong>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: holders[int(m.group(1))], text)


def format_answer(text):
    """빈 줄=문단, '- '=글머리 목록, '1. '=번호 목록, **굵게**, [글자](주소)=링크"""
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [l.rstrip() for l in block.split("\n") if l.strip()]
        buf, kind = [], None

        def flush():
            if not buf:
                return
            if kind == "ul":
                out.append("<ul>" + "".join("<li>%s</li>" % inline(x) for x in buf) + "</ul>")
            elif kind == "ol":
                out.append("<ol>" + "".join("<li>%s</li>" % inline(x) for x in buf) + "</ol>")
            else:
                out.append("<p>" + "<br>".join(inline(x) for x in buf) + "</p>")
            buf.clear()

        for l in lines:
            s = l.strip()
            m_ul = re.match(r"^[-•·]\s+(.*)", s)
            m_ol = re.match(r"^\d+[.)]\s+(.*)", s)
            k, body = ("ul", m_ul.group(1)) if m_ul else ("ol", m_ol.group(1)) if m_ol else ("p", s)
            if k != kind:
                flush()
                kind = k
            buf.append(body)
        flush()
    return "\n".join(out)


def plain(text):
    t = LINK_MD.sub(r"\1", text)
    t = BOLD.sub(r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


# ---------------------------------------------------------------- 화면 조각
E = lambda s: html.escape(str(s), True)

CHAT_ICON = ('<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="currentColor" '
             'd="M12 3C6.5 3 2 6.6 2 11c0 2.4 1.3 4.6 3.4 6.1L4.6 21l4.2-2.3c1 .2 2.1.3 3.2.3 5.5 0 10-3.6 '
             '10-8s-4.5-8-10-8z"/></svg>')


def chat_parts(cfg):
    key = (cfg.get("channel_plugin_key") or "").strip()
    url = cfg.get("channel_chat_url") or "#"
    if key:
        script = ("""<script>(function(){var w=window;if(w.ChannelIO){return;}var ch=function(){ch.c(arguments);};"""
                  """ch.q=[];ch.c=function(a){ch.q.push(a);};w.ChannelIO=ch;function l(){if(w.ChannelIOInitialized)"""
                  """{return;}w.ChannelIOInitialized=true;var s=document.createElement("script");s.async=true;"""
                  """s.src="https://cdn.channel.io/plugin/ch-plugin-web.js";document.head.appendChild(s);}"""
                  """if(document.readyState==="complete"){l();}else{w.addEventListener("DOMContentLoaded",l);"""
                  """w.addEventListener("load",l);}})();ChannelIO("boot",{"pluginKey":%s});</script>""" % json.dumps(key))
        button = ('<button type="button" class="btn-chat" onclick="ChannelIO(\'showMessenger\')">%s 채팅 상담하기</button>'
                  % CHAT_ICON)
        fab = ""  # 채널톡 공식 버튼이 화면 오른쪽 아래에 자동으로 나옵니다.
    else:
        script = ""
        button = ('<a class="btn-chat" href="%s" target="_blank" rel="noopener">%s 채팅 상담하기</a>' % (E(url), CHAT_ICON))
        fab = ('<a class="chat-fab" href="%s" target="_blank" rel="noopener" aria-label="채팅 상담">%s</a>'
               % (E(url), CHAT_ICON))
    return script, button, fab


def layout(cfg, title, body, root, desc="", path="", home=False):
    script, _, fab = chat_parts(cfg)
    full_title = title if home else "%s | %s" % (title, cfg["site_title"])
    canonical = cfg.get("site_url", "").rstrip("/") + "/" + path if cfg.get("site_url") else ""
    search = "" if home else (
        '<form class="mini-search" action="%sindex.html" method="get" role="search">'
        '<input type="search" name="q" placeholder="궁금한 내용을 검색해 보세요" aria-label="검색"></form>' % root)
    return """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
{canon}
<link rel="stylesheet" href="{root}assets/style.css">
<style>:root{{--primary:{color};--dark:{dark};}}</style>
</head>
<body data-root="{root}">
<header class="top">
  <div class="wrap top-in">
    <a class="logo" href="{root}index.html"><b>{brand}</b> 자주 묻는 질문</a>
    {search}
    <a class="home-link" href="{home_url}" target="_blank" rel="noopener">{home_name} ↗</a>
  </div>
</header>
<main>
{body}
</main>
<footer class="foot">
  <div class="wrap">
    <p><b>학습지원센터</b> ☎ {phone} · {hours}</p>
    <p class="muted">© 단꿈아이. All rights reserved.</p>
  </div>
</footer>
{fab}
<script src="{root}assets/search.js" defer></script>
{script}
</body>
</html>
""".format(title=E(full_title), desc=E(desc or cfg.get("site_description", "")),
           canon='<link rel="canonical" href="%s">' % E(canonical) if canonical else "",
           root=root, color=E(cfg.get("primary_color", "#FF1E00")), dark=E(cfg.get("dark_color", "#141414")),
           brand=brand_html(cfg.get("brand_name", "")),
           search=search, home_url=E(cfg.get("homepage_url", "#")), home_name=E(cfg.get("homepage_name", "홈페이지")),
           body=body, phone=E(cfg.get("contact_phone", "")), hours=E(cfg.get("contact_hours", "")),
           fab=fab, script=script)


def brand_html(name):
    """브랜드 이름의 마지막 글자(단꿈m의 m)만 주 색상으로 표시"""
    if len(name) < 2:
        return E(name)
    return '%s<span class="brand-pt">%s</span>' % (E(name[:-1]), E(name[-1]))


def badge(item):
    return ' <span class="badge-new">NEW</span>' if item["new"] else ""


def help_box(cfg):
    _, button, _ = chat_parts(cfg)
    return """<section class="help">
  <div>
    <h2>원하는 답을 찾지 못하셨나요?</h2>
    <p>학습지원센터에 문의해 주시면 빠르게 도와드리겠습니다.<br>☎ {phone} · {hours}</p>
  </div>
  {button}
</section>""".format(phone=E(cfg.get("contact_phone", "")), hours=E(cfg.get("contact_hours", "")), button=button)


def q_list(items, root):
    return "<ul class=\"q-list\">" + "".join(
        '<li><a href="%sarticles/%s.html"><span>%s%s</span><i>›</i></a></li>'
        % (root, it["id"], E(it["q"]), badge(it)) for it in items) + "</ul>"


# ---------------------------------------------------------------- 페이지 만들기
def write(rel, content):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def build_index(cfg, cats, items):
    top = sorted([i for i in items if i["top"] is not None],
                 key=lambda x: (x["top"], x["order"], to_int(x["id"])))[: int(cfg.get("top_count", 5))]
    top_html = ""
    if top:
        cards_top = ""
        for n, it in enumerate(top, 1):
            if it["thumb"]:
                src = it["thumb"] if it["thumb"].startswith("http") else it["thumb"].lstrip("/")
                thumb = '<img src="%s" alt="" loading="lazy">' % E(src)
            else:
                thumb = '<span class="thumb-q">Q</span>'
            cards_top += ('<li><a class="top-card" href="articles/%s.html"><div class="thumb">%s</div>'
                          '<div class="t-body"><em>%d</em><span>%s%s</span></div></a></li>'
                          % (it["id"], thumb, n, E(it["q"]), badge(it)))
        top_html = '<section class="block"><h2>%s</h2><ul class="top-cards">%s</ul></section>' % (
            E(cfg.get("top_title", "자주 묻는 질문")), cards_top)
    cards = "".join(
        '<a class="cat-card" href="categories/%s.html"><h3>%s</h3><p>%s</p><span>%d개의 질문</span></a>'
        % (c["slug"], E(c["name"]), E(c["desc"]), len(c["items"])) for c in cats if c["items"])
    body = """<section class="hero">
  <div class="wrap">
    <h1>무엇을 도와드릴까요?</h1>
    <p>{desc}</p>
    <form class="big-search" role="search" onsubmit="return false">
      <input id="q" type="search" placeholder="궁금한 내용을 검색해 보세요" aria-label="검색" autocomplete="off">
    </form>
  </div>
</section>
<div class="wrap">
  <section id="results" class="block" hidden>
    <h2 id="results-title">검색 결과</h2>
    <ul class="q-list" id="results-list"></ul>
  </section>
  <div id="home-content">
    {top}
    <section class="block"><h2>분류별로 찾아보기</h2><div class="cat-grid">{cards}</div></section>
  </div>
  {help}
</div>""".format(desc=E(cfg.get("site_description", "")), top=top_html, cards=cards, help=help_box(cfg))
    write("index.html", layout(cfg, cfg["site_title"], body, "", path="", home=True))


def build_category(cfg, cat, cats):
    others = "".join('<a href="%s.html">%s</a>' % (c["slug"], E(c["name"])) for c in cats if c["items"] and c is not cat)
    body = """<div class="wrap">
  <nav class="crumb"><a href="../index.html">홈</a> › <span>{name}</span></nav>
  <section class="block page-head"><h1>{name}</h1><p>{desc}</p></section>
  <section class="block">{list}</section>
  <section class="block"><h2 class="small">다른 분류</h2><div class="chips">{others}</div></section>
  {help}
</div>""".format(name=E(cat["name"]), desc=E(cat["desc"]), list=q_list(cat["items"], "../"), others=others,
                 help=help_box(cfg))
    write("categories/%s.html" % cat["slug"],
          layout(cfg, cat["name"], body, "../", desc=cat["desc"], path="categories/%s.html" % cat["slug"]))


def build_article(cfg, it):
    cat = it["cat"]
    imgs = ""
    for u in it["images"]:
        src = u if u.startswith("http") else "../" + u.lstrip("/")
        imgs += '<img src="%s" alt="%s" loading="lazy">' % (E(src), E(it["q"]))
    related = [x for x in cat["items"] if x is not it]
    rel_html = ('<section class="block"><h2 class="small">%s의 다른 질문</h2>%s</section>'
                % (E(cat["name"]), q_list(related, "../"))) if related else ""
    updated = '<p class="muted">최종 수정일 %s</p>' % E(it["updated"]) if it["updated"] else ""
    body = """<div class="wrap narrow">
  <nav class="crumb"><a href="../index.html">홈</a> › <a href="../categories/{slug}.html">{cname}</a></nav>
  <article class="article">
    <h1>{q}{badge}</h1>
    {updated}
    <div class="answer">{a}{imgs}</div>
  </article>
  {related}
  {help}
</div>""".format(slug=cat["slug"], cname=E(cat["name"]), q=E(it["q"]), badge=badge(it), updated=updated,
                 a=format_answer(it["a"]), imgs=imgs, related=rel_html, help=help_box(cfg))
    write("articles/%s.html" % it["id"],
          layout(cfg, it["q"], body, "../", desc=plain(it["a"])[:120], path="articles/%s.html" % it["id"]))


def build_extras(cfg, cats, items):
    index = [{"id": it["id"], "q": it["q"], "a": plain(it["a"]), "c": it["cat"]["name"], "new": it["new"]} for it in items]
    write("assets/search-index.json", json.dumps(index, ensure_ascii=False))
    base = (cfg.get("site_url") or "").rstrip("/")
    if base:
        urls = [base + "/"] + [base + "/categories/%s.html" % c["slug"] for c in cats if c["items"]] + \
               [base + "/articles/%s.html" % it["id"] for it in items]
        write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
              + "".join("  <url><loc>%s</loc></url>\n" % E(u) for u in urls) + "</urlset>\n")
        write("robots.txt", "User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n" % base)
    write(".nojekyll", "")
    body = ('<div class="wrap narrow"><section class="block page-head"><h1>페이지를 찾을 수 없습니다</h1>'
            '<p>삭제되었거나 주소가 바뀐 질문일 수 있습니다.</p></section>'
            '<p><a class="btn-line" href="%s/index.html">자주 묻는 질문 처음으로</a></p></div>' % base)
    write("404.html", layout(cfg, "페이지를 찾을 수 없습니다", body, base + "/" if base else "", path="404.html"))


def main():
    cfg = load_config()
    cats = load_categories(read_csv(cfg.get("category_csv_url"), "data/categories.csv"))
    items = load_faq(read_csv(cfg.get("faq_csv_url"), "data/faq.csv"), cats)
    if not items:
        fail("노출할 질문이 하나도 없습니다. 시트 내용을 확인해 주세요.")
    cats.sort(key=lambda c: c["order"])

    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(OUT, "assets"))
    if os.path.isdir(os.path.join(ROOT, "images")):
        shutil.copytree(os.path.join(ROOT, "images"), os.path.join(OUT, "images"))

    build_index(cfg, cats, items)
    for c in cats:
        if c["items"]:
            build_category(cfg, c, cats)
    for it in items:
        build_article(cfg, it)
    build_extras(cfg, cats, items)

    now = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    print("완료 (%s): 분류 %d개, 질문 %d개, 주의 %d건" % (now, sum(1 for c in cats if c["items"]), len(items), len(warnings)))


if __name__ == "__main__":
    main()
