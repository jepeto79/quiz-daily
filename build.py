#!/usr/bin/env python3
"""
퀴즈줍줍 / 지원금줍줍 — 정적 SEO 빌드 스크립트 (두 사이트 공용)

하는 일
  1. data/*.json 을 읽어 index.html 안의 정적 카드 목록(FEED:STATIC)을 다시 채웁니다.
     → 자바스크립트를 실행하지 않는 검색로봇도 오늘의 정답·마감일을 HTML에서 바로 읽습니다.
  2. index.html 의 <title>, meta description, 구조화 데이터(JSON-LD)를 오늘 날짜로 갱신합니다.
  3. 이벤트·지원사업별 상세 페이지를 q/ 또는 g/ 폴더에 만듭니다. 한 번 만든 페이지는 지우지 않습니다.
     → 날짜별 정답·공고가 검색 유입을 받는 자산이 됩니다.
  4. sitemap.xml 과 feed.xml(RSS)을 다시 씁니다.

사용법
  python3 build.py            # 빌드 후 결과 요약 출력
  python3 build.py --check    # 파일을 쓰지 않고 점검만

데이터만 고치고 이 스크립트를 돌리면 사이트 전체가 맞춰 갱신됩니다.
"""
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
TODAY = datetime.now(KST).date()
CHECK_ONLY = "--check" in sys.argv

QUIZ_CAT = {"public": "공공기관 퀴즈", "apptech": "앱테크·금융", "free": "무료 이벤트"}
GRANT_CAT = {"smallbiz": "소상공인", "startup": "개인사업자·창업", "tech": "IT·R&D·고용"}
WEEKDAY = ["월", "화", "수", "목", "금", "토", "일"]


# ---------------------------------------------------------------- 공통 도우미
def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def parse_date(text):
    y, m, d = (int(x) for x in str(text)[:10].split("-"))
    return date(y, m, d)


def kdate(d):
    return "%d월 %d일" % (d.month, d.day)


def short_date(d):
    return "%d.%d(%s)" % (d.month, d.day, WEEKDAY[d.weekday()])


def days_left(deadline):
    return (deadline - TODAY).days


def dday_label(days):
    if days == 0:
        return "오늘 마감"
    if days > 0:
        return "D-%d" % days
    return "마감"


def dday_class(days):
    if days <= 0:
        return "dday dday--today"
    if days <= 3:
        return "dday dday--hot"
    if days <= 7:
        return "dday dday--soon"
    return "dday"


def clip(text, limit):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def write(path, text):
    text = text.replace("\r\n", "\n")
    if CHECK_ONLY:
        return
    old = path.read_text("utf-8") if path.exists() else None
    if old != text:
        path.write_text(text, "utf-8")


# ---------------------------------------------------------------- 사이트 설정
class Site:
    def __init__(self):
        events = ROOT / "data" / "events.json"
        grants = ROOT / "data" / "grants.json"
        if events.exists():
            self.kind = "quiz"
            self.raw = json.loads(events.read_text("utf-8"))
            meta = self.raw["site"]
            self.items = self.raw["events"]
            self.base = meta["base_url"].rstrip("/") + "/"
            self.name = meta["name"]
            self.detail_dir = "q"
            self.cat_label = QUIZ_CAT
        elif grants.exists():
            self.kind = "grant"
            self.raw = json.loads(grants.read_text("utf-8"))
            meta = self.raw["site"]
            self.items = self.raw["grants"]
            self.base = meta["url"].rstrip("/") + "/"
            self.name = meta["name"]
            self.detail_dir = "g"
            self.cat_label = GRANT_CAT
        else:
            raise SystemExit("data/events.json 또는 data/grants.json 이 없습니다.")

        for item in self.items:
            item["_deadline"] = parse_date(item["deadline"])
        self.alive = sorted(
            (i for i in self.items if days_left(i["_deadline"]) >= 0),
            key=lambda i: (i["_deadline"], i.get("title", "")),
        )

    def detail_url(self, item):
        return "%s%s/%s.html" % (self.base, self.detail_dir, item["id"])


# ---------------------------------------------------------------- 카드 마크업
def quiz_card(ev, with_answer=True):
    days = days_left(ev["_deadline"])
    cat = ev.get("category") if ev.get("category") in QUIZ_CAT else "public"
    source = ev.get("source") or ""
    if ev.get("source_url"):
        source_html = '<a href="%s" target="_blank" rel="noopener nofollow">%s</a>' % (
            esc(ev["source_url"]),
            esc(source or "출처"),
        )
    else:
        source_html = esc(source)

    answers = ev.get("answers") or []
    if answers and with_answer:
        rows = "".join(
            '<div class="answer-row">%s<span class="answer-value">%s</span></div>'
            % (
                '<span class="answer-label">%s</span>' % esc(a.get("label")) if a.get("label") else "",
                esc(a.get("value")),
            )
            for a in answers
        )
        note = '<p class="answer-note">%s</p>' % esc(ev.get("answer_note")) if ev.get("answer_note") else ""
        answer_html = '<div class="answers">%s%s</div>' % (rows, note)
    elif ev.get("type") == "survey" and with_answer:
        answer_html = '<div class="answers"><p class="answer-note">%s</p></div>' % esc(
            ev.get("answer_note") or "정답이 없는 설문형 이벤트입니다."
        )
    else:
        answer_html = ""

    return (
        '<article class="card" id="event-%(id)s">'
        '<div class="card-top">'
        '<span class="chip chip--%(cat)s">%(catlabel)s</span>'
        '<span class="%(dcls)s">%(dlabel)s</span>'
        "</div>"
        '<h2 class="card-title">%(title)s</h2>'
        '<dl class="meta">'
        "<dt>주최</dt><dd>%(org)s</dd>"
        '<dt>경품</dt><dd class="prize">%(prize)s</dd>'
        "<dt>발표</dt><dd>%(announce)s</dd>"
        "</dl>"
        '<p class="question">%(question)s</p>'
        "%(answers)s"
        '<div class="card-foot">'
        '<p class="deadline">마감 <strong>%(deadline)s %(dtime)s</strong></p>'
        '<a class="join-btn" href="%(url)s" target="_blank" rel="noopener nofollow">%(link)s</a>'
        "</div>"
        '<p class="card-source">출처 %(source)s · %(verified)s</p>'
        '<p class="card-more"><a href="%(detail)s">%(detail_label)s &rsaquo;</a></p>'
        "</article>"
    ) % {
        "id": esc(ev["id"]),
        "cat": cat,
        "catlabel": esc(QUIZ_CAT[cat]),
        "dcls": dday_class(days),
        "dlabel": dday_label(days),
        "title": esc(ev.get("title")),
        "org": esc(ev.get("org")),
        "prize": esc(ev.get("prize")),
        "announce": esc(ev.get("announce") or "공지 참고"),
        "question": esc(ev.get("question") or ev.get("howto")),
        "answers": answer_html,
        "deadline": esc(short_date(ev["_deadline"])),
        "dtime": esc(ev.get("deadline_time") or "23:59"),
        "url": esc(ev.get("url")),
        "link": esc(ev.get("link_label") or "바로 참여하기"),
        "source": source_html,
        "verified": esc(ev.get("verified")),
        "detail": esc("%s/%s.html" % (SITE.detail_dir, ev["id"])),
        "detail_label": "정답 자세히 보기",
    }


def grant_card(g):
    days = days_left(g["_deadline"])
    cat = g.get("category") if g.get("category") in GRANT_CAT else "smallbiz"
    tags = "".join('<span class="tag">#%s</span>' % esc(t) for t in (g.get("tags") or [])[:4])
    source = g.get("source") or "공고 원문"
    if g.get("source_url"):
        source_html = '<a href="%s" target="_blank" rel="noopener nofollow">%s</a>' % (
            esc(g["source_url"]),
            esc(source),
        )
    else:
        source_html = esc(source)

    return (
        '<article class="card" id="grant-%(id)s">'
        '<div class="card-top">'
        '<span class="chip chip--%(cat)s">%(catlabel)s</span>'
        "%(region)s"
        '<span class="%(dcls)s">%(dlabel)s</span>'
        "</div>"
        '<h2 class="card-title">%(title)s</h2>'
        '<div class="amount">%(amount)s</div>'
        '<dl class="meta">'
        "<dt>주관</dt><dd>%(org)s</dd>"
        "<dt>대상</dt><dd>%(target)s</dd>"
        '<dt>지원</dt><dd class="benefit">%(benefit)s</dd>'
        "</dl>"
        "%(tags)s"
        '<div class="card-foot">'
        '<p class="deadline">접수 마감 <strong>%(deadline)s %(dtime)s</strong></p>'
        '<a class="join-btn" href="%(url)s" target="_blank" rel="noopener nofollow">자세히 보기</a>'
        "</div>"
        '<p class="card-source">출처 %(source)s · %(verified)s</p>'
        '<p class="card-more"><a href="%(detail)s">지원 내용 정리 보기 &rsaquo;</a></p>'
        "</article>"
    ) % {
        "id": esc(g["id"]),
        "cat": cat,
        "catlabel": esc(GRANT_CAT[cat]),
        "region": '<span class="region">%s</span>' % esc(g["region"]) if g.get("region") else "",
        "dcls": dday_class(days),
        "dlabel": dday_label(days),
        "title": esc(g.get("title")),
        "amount": esc(g.get("amount_tag") or "지원 내용 참고"),
        "org": esc(g.get("org")),
        "target": esc(g.get("target")),
        "benefit": esc(g.get("benefit")),
        "tags": '<p class="tags">%s</p>' % tags if tags else "",
        "deadline": esc(short_date(g["_deadline"])),
        "dtime": esc(g.get("deadline_time") or ""),
        "url": esc(g.get("url")),
        "source": source_html,
        "verified": esc(g.get("verified")),
        "detail": esc("%s/%s.html" % (SITE.detail_dir, g["id"])),
    }


def card(item):
    return quiz_card(item) if SITE.kind == "quiz" else grant_card(item)


# ---------------------------------------------------------------- index.html
def build_index():
    path = ROOT / "index.html"
    html_text = path.read_text("utf-8")
    n = len(SITE.alive)
    md = kdate(TODAY)

    if SITE.kind == "quiz":
        parts = []
        if any(i.get("category") == "apptech" for i in SITE.alive):
            parts.append("캐시워크·토스 앱테크 정답")
        if any(i.get("category") == "public" for i in SITE.alive):
            parts.append("공공기관 퀴즈 정답")
        if not parts:
            parts.append("오늘의 퀴즈 정답")
        title = "%s (%s) - 퀴즈줍줍" % (" · ".join(parts), md)
        desc = (
            "%s 캐시워크 돈버는퀴즈·토스 행운퀴즈 정답과 지금 응모 가능한 공공기관 퀴즈·설문·무료 이벤트 "
            "%d건을 마감 임박순으로 정리했습니다. 정답 복사하고 바로 참여하세요." % (md, n)
        )
        summary = "지금 응모 가능한 이벤트 <strong>%d건</strong> · 마감 임박순" % n
        feed_label = "오늘 정답"
        today_count = sum(1 for i in SITE.alive if days_left(i["_deadline"]) == 0)
        lead = (
            "%s 기준, 지금 응모 가능한 이벤트 %d건%s입니다. 캐시워크·토스 같은 앱테크 정답과 "
            "공공기관 퀴즈·설문 정답을 마감 임박순으로 정리했고, 카드의 ‘정답 복사’로 바로 옮길 수 있습니다."
            % (md, n, "(오늘 마감 %d건)" % today_count if today_count else "")
        )
    else:
        title = "정부지원금·소상공인 지원사업 마감 임박 %d건 (%s) - 지원금줍줍" % (n, md)
        desc = (
            "%s 기준 지금 신청 가능한 정부지원사업 %d건을 한눈에. 소상공인·개인사업자·1인 창업·IT/SW "
            "지원사업의 대상·지원금·마감일을 공고 원문에서 확인해 마감 임박순으로 정리했습니다." % (md, n)
        )
        summary = "지금 접수 중인 지원사업 <strong>%d건</strong> · 마감 임박순" % n
        feed_label = "지원사업"
        first = SITE.alive[0] if SITE.alive else None
        lead = (
            "%s 기준, 접수 마감이 남은 지원사업 %d건입니다.%s 대상·지원 금액·신청 방법은 공고 원문에서 "
            "확인한 내용만 실었습니다."
            % (md, n, " 가장 급한 마감은 %s %s입니다." % (short_date(first["_deadline"]), first.get("title")) if first else "")
        )

    cards = "\n".join(card(i) for i in SITE.alive)
    static_block = (
        "  <!-- FEED:STATIC:START — 검색로봇·자바스크립트 없는 환경을 위한 정적 목록. build.py가 매일 다시 채웁니다. -->\n"
        "  <section id=\"feed\" class=\"feed\" aria-label=\"%s 목록\">\n%s\n  </section>\n"
        "  <!-- FEED:STATIC:END -->" % (feed_label, cards)
    )
    html_text = re.sub(
        r"  <!-- FEED:STATIC:START.*?<!-- FEED:STATIC:END -->",
        lambda m: static_block,
        html_text,
        count=1,
        flags=re.S,
    )

    html_text = re.sub(r"<title>.*?</title>", "<title>%s</title>" % esc(title), html_text, count=1, flags=re.S)
    html_text = re.sub(
        r'<meta name="description" content="[^"]*">',
        '<meta name="description" content="%s">' % esc(desc),
        html_text,
        count=1,
    )
    html_text = re.sub(
        r'<meta property="og:title" content="[^"]*">',
        '<meta property="og:title" content="%s">' % esc(title),
        html_text,
        count=1,
    )
    html_text = re.sub(
        r'<meta name="twitter:title" content="[^"]*">',
        '<meta name="twitter:title" content="%s">' % esc(title),
        html_text,
        count=1,
    )
    html_text = re.sub(
        r'<p class="summary" id="summary"[^>]*>.*?</p>',
        '<p class="summary" id="summary" role="status" aria-live="polite">%s</p>' % summary,
        html_text,
        count=1,
        flags=re.S,
    )
    html_text = re.sub(
        r'<p class="lead" id="lead">.*?</p>',
        lambda m: '<p class="lead" id="lead">%s</p>' % esc(lead),
        html_text,
        count=1,
        flags=re.S,
    )

    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": SITE.base + "#website",
                "name": SITE.name,
                "url": SITE.base,
                "inLanguage": "ko-KR",
                "publisher": {"@type": "Organization", "name": SITE.name, "url": SITE.base},
            },
            {
                "@type": "CollectionPage",
                "@id": SITE.base + "#page",
                "url": SITE.base,
                "name": title,
                "description": desc,
                "dateModified": "%sT%s+09:00" % (TODAY.isoformat(), datetime.now(KST).strftime("%H:%M:%S")),
                "isPartOf": {"@id": SITE.base + "#website"},
                "inLanguage": "ko-KR",
            },
            {
                "@type": "ItemList",
                "name": "%s (%s)" % (SITE.name, md),
                "numberOfItems": n,
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": idx,
                        "name": i.get("title"),
                        "url": SITE.detail_url(i),
                    }
                    for idx, i in enumerate(SITE.alive, start=1)
                ],
            },
        ],
    }
    ld_block = (
        "<!-- SEO:LD:START -->\n"
        '<script type="application/ld+json">\n%s\n</script>\n'
        "<!-- SEO:LD:END -->" % json.dumps(ld, ensure_ascii=False, indent=2)
    )
    html_text = re.sub(
        r"<!-- SEO:LD:START -->.*?<!-- SEO:LD:END -->",
        lambda m: ld_block,
        html_text,
        count=1,
        flags=re.S,
    )

    write(path, html_text)
    return title, desc, n


# ---------------------------------------------------------------- 상세 페이지
DETAIL_STYLE = """
  .detail-wrap { max-width: 760px; }
  .crumbs { margin: 18px 0 10px; font-size: 12.5px; color: var(--ink-faint); }
  .crumbs a { color: var(--ink-soft); text-decoration: none; }
  .crumbs a:hover { text-decoration: underline; }
  .snapshot { margin: 0 0 14px; padding: 10px 14px; font-size: 12.5px; color: #6a5300;
    background: #fffbe9; border: 1px solid #f2e2a8; border-radius: 12px; }
  .card-more { margin: 0; font-size: 13px; }
  .card-more a { color: var(--accent); font-weight: 700; text-decoration: none; }
  .card-more a:hover { text-decoration: underline; }
  .related { margin: 26px 0 10px; }
  .related h2 { margin: 0 0 10px; font-size: 15px; letter-spacing: -.01em; }
  .related ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; }
  .related li { padding: 10px 12px; font-size: 13.5px; background: var(--card);
    border: 1px solid var(--line); border-radius: 12px; }
  .related li a { color: var(--ink); text-decoration: none; font-weight: 600; }
  .related li a:hover { color: var(--accent); }
  .related .r-meta { display: block; margin-top: 2px; font-size: 12px; color: var(--ink-faint); font-weight: 400; }
  .detail-foot { margin: 26px 0 40px; font-size: 12.5px; color: var(--ink-soft); }
  .detail-foot a { color: var(--ink-soft); }
"""

DETAIL_SCRIPT = """
document.querySelectorAll('.copy-btn').forEach(function (btn) {
  btn.addEventListener('click', function () {
    var text = btn.getAttribute('data-answer') || '';
    var done = function () { btn.textContent = '복사됨 ✓'; setTimeout(function () { btn.textContent = '정답 복사'; }, 1800); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, done);
    } else {
      var ta = document.createElement('textarea');
      ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); } catch (e) {}
      document.body.removeChild(ta); done();
    }
  });
});
"""


def detail_page(item, related):
    days = days_left(item["_deadline"])
    cat = item.get("category")
    label = SITE.cat_label.get(cat, "")
    is_quiz = SITE.kind == "quiz"

    if is_quiz:
        title_text = item.get("title") or ""
        date_hit = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", title_text)
        if "정답" in title_text and date_hit:
            # "캐시워크 돈버는퀴즈 오늘의 정답 (12월 10일)" → "12월 10일 캐시워크 돈버는퀴즈 정답"
            base_text = re.sub(r"\s*\([^)]*\d{1,2}\s*월[^)]*\d{1,2}\s*일[^)]*\)\s*$", "", title_text)
            base_text = base_text.replace("오늘의 정답", "정답").strip()
            page_title = "%s월 %s일 %s - 퀴즈줍줍" % (date_hit.group(1), date_hit.group(2), base_text)
        elif "정답" in title_text:
            page_title = "%s - 퀴즈줍줍" % title_text
        else:
            page_title = "%s 정답·참여 방법 - 퀴즈줍줍" % title_text
        answers = item.get("answers") or []
        first = answers[0]["value"] if answers else (item.get("answer_note") or "")
        page_desc = clip(
            "%s 정답: %s. 마감 %s %s. %s"
            % (title_text, first, short_date(item["_deadline"]),
               item.get("deadline_time") or "", item.get("howto") or ""),
            155,
        )
    else:
        page_title = "%s - 지원 대상·금액·마감일 | 지원금줍줍" % (item.get("title") or "")
        page_desc = clip(
            "%s | 대상: %s | 지원: %s | 접수 마감 %s. %s"
            % (item.get("title"), item.get("target"), item.get("benefit"),
               short_date(item["_deadline"]), item.get("org") or ""),
            155,
        )

    canonical = SITE.detail_url(item)
    og_image = SITE.base + "assets/og-cover.png"

    body_card = quiz_card(item, with_answer=False) if is_quiz else grant_card(item)
    # 상세 페이지에서는 목록으로 돌아가는 링크를 쓰지 않습니다(상대 경로가 달라짐).
    body_card = re.sub(r'<p class="card-more">.*?</p>', "", body_card, count=1, flags=re.S)
    if is_quiz:
        # 정답 행에는 복사 버튼을 붙입니다(정적 HTML + 작은 스크립트).
        answers = item.get("answers") or []
        block = ""
        if answers:
            rows = "".join(
                '<div class="answer-row">%s<span class="answer-value">%s</span>'
                '<button class="copy-btn" type="button" data-answer="%s">정답 복사</button></div>'
                % (
                    '<span class="answer-label">%s</span>' % esc(a.get("label")) if a.get("label") else "",
                    esc(a.get("value")),
                    esc(a.get("value")),
                )
                for a in answers
            )
            note = (
                '<p class="answer-note">%s</p>' % esc(item.get("answer_note"))
                if item.get("answer_note")
                else ""
            )
            block = '<div class="answers">%s%s</div>' % (rows, note)
        elif item.get("type") == "survey":
            block = '<div class="answers"><p class="answer-note">%s</p></div>' % esc(
                item.get("answer_note") or "정답이 없는 설문형 이벤트입니다."
            )
        if block:
            body_card = body_card.replace('<div class="card-foot">', block + '<div class="card-foot">', 1)

    related_html = ""
    if related:
        items_html = "".join(
            '<li><a href="%s.html">%s</a><span class="r-meta">%s · %s</span></li>'
            % (
                esc(r["id"]),
                esc(r.get("title")),
                esc(SITE.cat_label.get(r.get("category"), "")),
                esc("마감 " + short_date(r["_deadline"])),
            )
            for r in related
        )
        related_html = (
            '<section class="related" aria-labelledby="rel-title"><h2 id="rel-title">같이 볼 만한 %s</h2>'
            "<ul>%s</ul></section>"
            % ("정답" if SITE.kind == "quiz" else "지원사업", items_html)
        )

    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": (item.get("title") or "")[:110],
        "description": page_desc,
        "url": canonical,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "datePublished": "%sT08:45:00+09:00" % TODAY.isoformat(),
        "dateModified": "%sT%s+09:00" % (TODAY.isoformat(), datetime.now(KST).strftime("%H:%M:%S")),
        "inLanguage": "ko-KR",
        "image": og_image,
        "author": {"@type": "Organization", "name": SITE.name, "url": SITE.base},
        "publisher": {"@type": "Organization", "name": SITE.name, "url": SITE.base},
        "isPartOf": {"@type": "WebSite", "name": SITE.name, "url": SITE.base},
        "about": {"@type": "Thing", "name": label},
    }

    status_note = ""
    if days < 0:
        status_note = (
            '<p class="snapshot">이 %s는 <strong>%s 마감</strong>되었습니다. '
            "지금 응모·신청 가능한 목록은 <a href=\"../\">%s 홈</a>에서 확인하세요.</p>"
            % ("이벤트" if SITE.kind == "quiz" else "공고", short_date(item["_deadline"]), SITE.name)
        )
    else:
        status_note = (
            '<p class="snapshot">이 페이지는 %s 기준 정보입니다. %s 주최 측 사정으로 바뀔 수 있으니 '
            "이용 전 공식 페이지를 한 번 더 확인하세요.</p>"
            % (kdate(TODAY), "마감·경품은" if SITE.kind == "quiz" else "마감·지원 내용은")
        )

    return """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="robots" content="index, follow">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{site}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{og}">
<meta name="theme-color" content="{theme}">
<link rel="stylesheet" href="../style.css">
<style>{style}</style>
<script type="application/ld+json">
{ld}
</script>
</head>
<body>
<header class="site-header">
  <div class="wrap header-inner">
    <div class="brand">
      <a class="brand-mark" href="../" aria-label="{site} 홈">{mark}</a>
      <div class="brand-text">
        <p class="brand-name"><a href="../" style="color:inherit;text-decoration:none">{site}</a></p>
        <p class="brand-tag">{tag}</p>
      </div>
    </div>
    <div class="header-meta">
      <p class="today">{md}</p>
      <p class="updated">{dlabel}</p>
    </div>
  </div>
</header>
<main class="wrap detail-wrap">
  <nav class="crumbs" aria-label="위치"><a href="../">{site}</a> › <span>{label}</span></nav>
  {status}
  {card}
  {related}
  <p class="detail-foot">자료 출처와 확인 시점은 카드 하단에 적혀 있습니다. 이 사이트는 각 기관·앱의 공개 안내를 정리해 알려 드리는 정보 사이트이며, 응모·신청을 대신하지 않습니다. · <a href="../">오늘 목록 전체 보기</a></p>
</main>
<footer class="site-footer">
  <div class="wrap">
    <p class="footer-brand">{site}</p>
    <p class="footer-links"><a href="../about.html">사이트 소개</a> · <a href="../privacy.html">개인정보처리방침</a> · <a href="../sitemap.xml">사이트맵</a></p>
    <p class="footer-copy">© 2026 {site} · 매일 오전 업데이트</p>
  </div>
</footer>
<script>{script}</script>
</body>
</html>
""".format(
        title=esc(page_title),
        desc=esc(page_desc),
        canonical=esc(canonical),
        site=esc(SITE.name),
        og=esc(og_image),
        theme="#1b2b5b" if SITE.kind == "quiz" else "#11334d",
        style=DETAIL_STYLE,
        ld=json.dumps(ld, ensure_ascii=False, indent=2),
        mark="🎁" if SITE.kind == "quiz" else "💰",
        tag=esc(SITE.raw["site"].get("tagline") or ("공공기관 퀴즈·앱테크 정답을 매일" if SITE.kind == "quiz" else "소상공인·개인사업자 지원사업을 매일")),
        md=kdate(TODAY),
        dlabel=dday_label(days),
        label=esc(label),
        status=status_note,
        card=body_card,
        related=related_html,
        script=DETAIL_SCRIPT,
    )


def build_details():
    out = ROOT / SITE.detail_dir
    out.mkdir(exist_ok=True)
    written = 0
    for item in SITE.alive:
        related = [r for r in SITE.alive if r is not item][:5]
        path = out / ("%s.html" % item["id"])
        text = detail_page(item, related)
        if not path.exists() or path.read_text("utf-8") != text:
            write(path, text)
            written += 1
    return written


# ---------------------------------------------------------------- sitemap / RSS
def build_sitemap():
    entries = [
        ("%s" % SITE.base, TODAY, "daily", "1.0"),
        ("%sabout.html" % SITE.base, file_date(ROOT / "about.html"), "monthly", "0.6"),
        ("%sprivacy.html" % SITE.base, file_date(ROOT / "privacy.html"), "yearly", "0.3"),
    ]
    detail_dir = ROOT / SITE.detail_dir
    if detail_dir.is_dir():
        for f in sorted(detail_dir.glob("*.html")):
            entries.append(("%s%s/%s" % (SITE.base, SITE.detail_dir, f.name), file_date(f), "monthly", "0.8"))

    body = "\n".join(
        "  <url>\n    <loc>%s</loc>\n    <lastmod>%s</lastmod>\n"
        "    <changefreq>%s</changefreq>\n    <priority>%s</priority>\n  </url>" % (esc(u), d.isoformat(), c, p)
        for u, d, c, p in entries
    )
    write(
        ROOT / "sitemap.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % body,
    )
    return len(entries)


def file_date(path):
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, KST).date()
    except OSError:
        return TODAY


def build_feed():
    now = datetime.now(KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
    entries = []
    for item in SITE.alive[:20]:
        if SITE.kind == "quiz":
            answers = item.get("answers") or []
            ans = " / ".join("%s: %s" % (a.get("label") or "정답", a.get("value")) for a in answers)
            body_text = "%s\n\n정답: %s\n\n%s\n\n마감: %s %s\n경품: %s\n참여: %s\n정리 안내: %s" % (
                item.get("question") or item.get("howto") or item.get("title"),
                ans or item.get("answer_note") or "설문형",
                item.get("howto") or "",
                item.get("deadline"),
                item.get("deadline_time") or "",
                item.get("prize") or "",
                item.get("url") or "",
                item.get("answer_note") or "",
            )
            title = item.get("title") if "정답" in (item.get("title") or "") else "%s 정답" % item.get("title")
        else:
            body_text = "%s\n\n대상: %s\n지원: %s\n접수: %s ~ %s\n신청 방법: %s\n문의: %s\n공고 원문: %s" % (
                item.get("title"),
                item.get("target"),
                item.get("benefit"),
                item.get("open") or "",
                item.get("deadline"),
                item.get("howto") or "",
                item.get("contact") or "",
                item.get("url") or "",
            )
            title = item.get("title")

        entries.append(
            "    <item>\n"
            "      <title>%s</title>\n"
            "      <link>%s</link>\n"
            "      <guid isPermaLink=\"true\">%s</guid>\n"
            "      <description>%s</description>\n"
            "      <pubDate>%s</pubDate>\n"
            "    </item>" % (xml_escape(title), xml_escape(SITE.detail_url(item)), xml_escape(SITE.detail_url(item)),
                            xml_escape(body_text), now)
        )

    write(
        ROOT / "feed.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n  <channel>\n'
        "    <title>%s</title>\n    <link>%s</link>\n    <description>%s</description>\n"
        "    <language>ko</language>\n    <lastBuildDate>%s</lastBuildDate>\n%s\n"
        "  </channel>\n</rss>\n"
        % (
            xml_escape(SITE.name),
            xml_escape(SITE.base),
            xml_escape(SITE.raw["site"].get("tagline") or SITE.name + " 오늘의 정리"),
            now,
            "\n".join(entries),
        ),
    )
    return len(entries)


# ---------------------------------------------------------------- 실행
SITE = Site()

if __name__ == "__main__":
    title, desc, n = build_index()
    written = build_details()
    urls = build_sitemap()
    feeds = build_feed()
    print("[%s] %s" % (TODAY.isoformat(), SITE.name))
    print("  제목: %s" % title)
    print("  현재 노출 %d건 · 상세 페이지 신규/갱신 %d개 · 사이트맵 URL %d개 · RSS %d건" % (n, written, urls, feeds))
    print("  확인: %s  (정적 카드가 HTML에 들어갔는지 브라우저 '페이지 소스 보기'로 확인)" % SITE.base)
