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
import os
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


# ---------------------------------------------------------------- 텔레그램 구독 배너
# 봇을 만든 뒤 이 값을 채우면 index.html 의 구독 버튼이 활성화됩니다.
#   1) 빌드할 때 환경변수로:  TELEGRAM_BOT_URL=https://t.me/내봇아이디 python3 build.py
#   2) 저장소에 남기려면 data/grants.json 의 site 에 "telegram_bot_url": "https://t.me/내봇아이디" 추가
# 값을 모르는 상태에서는 링크를 지어내지 않고 '준비 중' 버튼으로 둡니다.
def telegram_bot_url():
    url = (os.environ.get("TELEGRAM_BOT_URL") or "").strip()
    if not url:
        url = str((SITE.raw.get("site") or {}).get("telegram_bot_url") or "").strip()
    return url


def subscribe_banner():
    url = telegram_bot_url()
    is_quiz = SITE.kind == "quiz"
    data_name = "events.json" if is_quiz else "grants.json"
    if url:
        cta = ('<a class="subscribe-btn" href="%s" target="_blank" rel="noopener">'
               "텔레그램에서 구독하기</a>" % esc(url))
        extra = ""
    else:
        cta = ('<span class="subscribe-btn subscribe-btn--soon" aria-disabled="true">'
               "텔레그램 알림 준비 중</span>")
        extra = " 알림 채널을 준비하고 있습니다. 그동안은 이 페이지에서 매일 확인하세요."
    title = "📨 매일 아침 텔레그램으로 오늘의 정답 받기" if is_quiz else "📨 매일 아침 텔레그램으로 받기"
    if is_quiz:
        text = ("오늘의 퀴즈 정답과 응모 마감이 임박한 이벤트만 골라 매일 오전 9시에 보내 드립니다. "
                "무료입니다.%s" % extra)
    else:
        text = "마감이 가까운 지원사업만 골라 매일 오전 9시에 보내 드립니다. 무료입니다.%s" % extra
    note = ("구독하면 텔레그램 chat_id 하나만 저장하고, /stop 을 보내면 "
            "바로 발송이 멈춥니다. 이름·전화번호는 받지 않습니다.")
    lines = [
        "  <!-- SUBSCRIBE:START — build.py가 다시 그립니다. 손으로 \uace0치지 마세요.",
        "       버튼 링크: TELEGRAM_BOT_URL 환경변수 또는 data/%s 의 site.telegram_bot_url 에" % data_name,
        "       https://t.me/<봇아이디> 를 넣고 python3 build.py 를 다시 실행하면 활성화됩니다. -->",
        '  <aside class="subscribe" aria-label="텔레그램 무료 알림">',
        '    <p class="subscribe-title">%s</p>' % title,
        '    <p class="subscribe-text">%s</p>' % text,
        "    %s" % cta,
        '    <p class="subscribe-note">%s</p>' % note,
        "  </aside>",
        "  <!-- SUBSCRIBE:END -->",
    ]
    return "\n".join(lines)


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

    html_text = re.sub(
        r"  <!-- SUBSCRIBE:START.*?<!-- SUBSCRIBE:END -->",
        lambda m: subscribe_banner(),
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
  .detail-h1 { margin: 4px 0 8px; font-size: 22px; line-height: 1.38; letter-spacing: -.025em; }
  .detail-lead { margin: 0 0 14px; font-size: 13.5px; color: var(--ink-soft); line-height: 1.7; }
  .snapshot { margin: 0 0 14px; padding: 10px 14px; font-size: 12.5px; color: #6a5300;
    background: #fffbe9; border: 1px solid #f2e2a8; border-radius: 12px; }
  .card-more { margin: 0; font-size: 13px; }
  .card-more a { color: var(--accent); font-weight: 700; text-decoration: none; }
  .card-more a:hover { text-decoration: underline; }
  .faq { margin: 28px 0 10px; }
  .faq h2 { margin: 0 0 10px; font-size: 16px; letter-spacing: -.01em; }
  .faq-list { display: grid; gap: 8px; }
  .faq-item { padding: 11px 14px; background: var(--card); border: 1px solid var(--line); border-radius: 12px; }
  .faq-item summary { cursor: pointer; font-size: 13.5px; font-weight: 600; color: var(--ink); list-style: none; }
  .faq-item summary::-webkit-details-marker { display: none; }
  .faq-item summary::before { content: "Q. "; color: var(--accent); font-weight: 700; }
  .faq-item[open] summary { margin-bottom: 6px; }
  .faq-item p { margin: 0; font-size: 13px; color: var(--ink-soft); line-height: 1.7; }
  .faq-item p a { color: var(--accent); font-weight: 600; text-decoration: none; }
  .faq-item p a:hover { text-decoration: underline; }
  .check-list { margin: 0 0 16px; padding: 0; list-style: none; display: grid; gap: 8px; }
  .check-list li { padding: 10px 13px; font-size: 13px; color: var(--ink-soft); line-height: 1.65;
    background: var(--card); border: 1px solid var(--line); border-radius: 12px; }
  .check-list .ck { margin-right: 7px; color: var(--accent); font-weight: 700; }
  .check-list strong { color: var(--ink); }
  .check-list a { color: var(--accent); font-weight: 600; text-decoration: none; }
  .check-list a:hover { text-decoration: underline; }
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


def kdate_wd(d):
    return "%d월 %d일(%s)" % (d.month, d.day, WEEKDAY[d.weekday()])


def deadline_text(item):
    """'12월 31일(목) 18:00' 형태. 시각이 00:00 이면 시각을 붙이지 않는다(하루 시작으로 오해 방지)."""
    when = kdate_wd(item["_deadline"])
    clock = (item.get("deadline_time") or "").strip()
    if clock in ("", "00:00"):
        return when
    return "%s %s" % (when, clock)


def quiz_date_label(text):
    """제목에 박힌 '12월 11일' 같은 날짜를 찾는다. 없으면 None."""
    hit = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", text or "")
    if not hit:
        return None
    return "%d월 %d일" % (int(hit.group(1)), int(hit.group(2)))


def quiz_base_title(text):
    """'캐시워크 돈버는퀴즈 오늘의 정답 (12월 11일)' → '캐시워크 돈버는퀴즈 정답'."""
    base = re.sub(r"\s*\([^)]*\d{1,2}\s*월[^)]*\d{1,2}\s*일[^)]*\)\s*$", "", text or "")
    base = base.replace("오늘의 정답", "정답").strip()
    return base or (text or "").strip()


def answer_summary(item):
    """FAQ에 쓸 정답 요약. data/events.json 의 answers 배열만 그대로 옮긴다."""
    answers = item.get("answers") or []
    if not answers:
        return ""
    if len(answers) == 1:
        return "정답은 %s입니다." % (answers[0].get("value") or "")
    rows = " / ".join(
        ("%s: %s" % (a.get("label"), a.get("value"))).strip(": ").strip() for a in answers
    )
    return "문항별 정답: %s." % rows


def quiz_faq(item):
    """data/events.json 에 실제로 있는 값만으로 만든 FAQ. 문항·정답·마감은 지어내지 않는다."""
    faq = []
    answers = item.get("answers") or []
    if answers:
        text = answer_summary(item)
        if item.get("answer_note"):
            text += " " + item["answer_note"]
        faq.append(("정답이 무엇인가요?", text.strip(), None))
    else:
        faq.append((
            "정답이 있나요?",
            item.get("answer_note") or "정답을 고르는 퀴즈가 아니라 설문·투표로 참여하는 이벤트입니다.",
            None,
        ))

    if item.get("howto"):
        faq.append(("어떻게 참여(응모)하나요?", item["howto"], item.get("url")))

    faq.append((
        "언제까지 참여할 수 있나요?",
        "마감은 %s %s입니다. 마감 이후에는 응모할 수 없습니다."
        % (kdate_wd(item["_deadline"]), item.get("deadline_time") or "23:59"),
        None,
    ))

    if item.get("announce"):
        text = item["announce"].strip()
        if not text.endswith((".", "다")):
            text += "."
        if "즉시" not in item["announce"]:
            text += " 발표 일정은 주최 측 사정으로 바뀔 수 있습니다."
        faq.append(("당첨자는 언제 발표하나요?", text, None))

    if item.get("prize"):
        faq.append(("경품은 무엇인가요?", item["prize"], None))

    faq.append((
        "이 정답 정보는 믿을 수 있나요?" if answers else "이 정보는 믿을 수 있나요?",
        "이 페이지는 %s의 공개 안내를 정리한 것입니다. 확인 기록: %s. 출처: %s. "
        "주최 측 사정으로 문항·정답·마감이 바뀔 수 있으니 응모 전 공식 페이지에서 한 번 더 확인하세요."
        % (item.get("org") or "주최 측", item.get("verified") or "확인 시점", item.get("source") or "카드 하단 참고"),
        None,
    ))
    return faq


def grant_period(item):
    when = deadline_text(item)
    try:
        start = kdate(parse_date(item["open"]))
    except (KeyError, TypeError, ValueError):
        return "%s까지" % when, when
    return "%s부터 %s까지" % (start, when), when


def grant_checklist(item):
    """공고 데이터에 있는 값만 체크리스트로 만든다. 서류 목록처럼 데이터에 없는 항목은 '공고문에서 확인'으로 안내한다."""
    rows = []
    if item.get("target"):
        rows.append(("지원 대상", ("내가 대상인지 확인: " + item["target"]), None))
    amount = (item.get("amount_tag") or "").strip()
    benefit = (item.get("benefit") or "").strip()
    if amount or benefit:
        text = ("%s — %s" % (amount, benefit)).strip(" —") if amount and benefit else (amount or benefit)
        rows.append(("지원 금액·내용", text, None))
    period, _deadline = grant_period(item)
    rows.append(("신청 기간", "접수 %s" % period, None))
    if item.get("howto") or item.get("url"):
        text = item.get("howto") or "공고 원문의 신청 방법을 참고하세요."
        rows.append(("접수처·신청 방법", "%s · %s" % (item.get("org") or "주관 기관", text), item.get("url")))
    if item.get("contact"):
        rows.append(("문의처", item["contact"], None))
    rows.append(("제출 서류", "공고 원문에 첨부된 공고문의 ‘제출 서류’ 항목에서 확인하세요. 이 사이트는 공고에 적힌 대상·지원 내용·마감일만 정리하고, 서류 목록은 옮겨 적지 않습니다.", None))
    return rows


def grant_faq(item):
    faq = []
    if item.get("target"):
        faq.append(("누가 신청할 수 있나요?", item["target"], None))
    amount = (item.get("amount_tag") or "").strip()
    benefit = (item.get("benefit") or "").strip()
    if amount or benefit:
        text = "%s — %s" % (amount, benefit) if amount and benefit else (amount or benefit)
        faq.append(("얼마를, 무엇을 지원받나요?", text.strip(), None))
    period, deadline_text = grant_period(item)
    faq.append(("언제까지 신청하나요?", "접수 기간은 %s입니다. 마감 뒤에는 접수할 수 없습니다." % period, None))
    if item.get("howto") or item.get("url"):
        text = item.get("howto") or "공고 원문에 적힌 방법으로 신청합니다."
        if not text.endswith((".", "다")):
            text += "."
        if item.get("url"):
            text += " 접수처 링크는 아래 카드의 ‘자세히 보기’ 버튼과 같습니다."
        faq.append(("어디에, 어떻게 신청하나요?", text, item.get("url")))
    faq.append((
        "필요한 서류는 무엇인가요?",
        "필요 서류와 세부 요건은 공고 원문에 첨부된 공고문의 ‘제출 서류’ 항목에 적혀 있습니다. "
        "이 사이트는 서류 목록을 따로 정리하지 않으니, 신청 전 공고문을 확인하세요.",
        None,
    ))
    if item.get("contact"):
        faq.append(("문의는 어디로 하나요?", "문의처는 %s입니다." % item["contact"], None))
    faq.append((
        "이 정보는 언제 확인했나요?",
        "공고 원문을 정리한 기록: %s. 출처: %s. 지원 내용과 마감은 주관 기관 사정으로 바뀔 수 있으니 "
        "신청 전 공고 원문을 한 번 더 확인하세요."
        % (item.get("verified") or "확인 시점", item.get("source") or "카드 하단 참고"),
        None,
    ))
    return faq


def faq_html(faq, heading, checklist=None, link_label="참여 링크 열기"):
    """FAQ(접이식) + (지원금줍줍이면) 체크리스트. 문항 텍스트는 JSON-LD와 같은 내용."""
    parts = []
    if checklist:
        rows = "".join(
            '<li><span class="ck">☐</span><strong>%s</strong> %s%s</li>'
            % (
                esc(name),
                esc(text),
                (' <a href="%s" target="_blank" rel="noopener nofollow">접수처 열기</a>' % esc(link)) if link else "",
            )
            for name, text, link in checklist
        )
        parts.append('<ul class="check-list">%s</ul>' % rows)
    rows = []
    for question, answer, link in faq:
        link_html = (
            ' <a href="%s" target="_blank" rel="noopener nofollow">%s</a>'
            % (esc(link), esc(link_label))
            if link
            else ""
        )
        rows.append(
            '<details class="faq-item"><summary>%s</summary><p>%s%s</p></details>'
            % (esc(question), esc(answer), link_html)
        )
    parts.append('<div class="faq-list">%s</div>' % "".join(rows))
    return (
        '<section class="faq" id="faq" aria-labelledby="faq-title">'
        '<h2 id="faq-title">%s</h2>%s</section>' % (esc(heading), "".join(parts))
    )


def detail_page(item, related):
    days = days_left(item["_deadline"])
    cat = item.get("category")
    label = SITE.cat_label.get(cat, "")
    is_quiz = SITE.kind == "quiz"
    title_text = (item.get("title") or "").strip()
    answers = item.get("answers") or []
    when_text = deadline_text(item)

    if is_quiz:
        date_label = quiz_date_label(title_text)
        base = quiz_base_title(title_text)
        has_answers = bool(answers)
        name = re.sub(r"\s*정답\s*$", "", base)  # '…돈버는퀴즈 정답' → '…돈버는퀴즈' (h1에서 '정답' 중복 방지)
        if date_label:
            page_title = "%s %s · 응모방법 · 마감일 - 퀴즈줍줍" % (date_label, base if has_answers else name)
            h1 = "%s %s 정답과 응모 방법·마감일" % (date_label, name)
        elif has_answers:
            page_title = "%s 정답 · 응모방법 · 마감일 - 퀴즈줍줍" % title_text
            h1 = "%s 정답과 응모 방법·마감일" % re.sub(r"\s*정답\s*$", "", title_text)
        else:
            page_title = "%s 응모방법 · 마감일 - 퀴즈줍줍" % title_text
            h1 = "%s 참여 방법과 마감일" % title_text
        if not has_answers:
            h1 += " (정답 없는 설문)"
            count = "정답 없는 설문·투표"
        elif len(answers) == 1:
            count = "정답: %s" % answers[0].get("value")
        else:
            count = "문항별 정답 %d개" % len(answers)
        head = "%s %s" % (date_label, base) if date_label else title_text
        page_desc = clip(
            "%s · %s · 마감일 %s %s · 응모방법 %s · 경품 %s"
            % (head, count, short_date(item["_deadline"]), item.get("deadline_time") or "",
               clip(item.get("howto") or "공식 페이지에서 참여", 52),
               clip(item.get("prize") or "카드 참고", 20)),
            155,
        )
        who = item.get("org") or "주최 측"
        subject = ("%s %s" % (date_label, name)) if date_label else "「%s」" % title_text
        prize = item.get("prize") or "카드 참고"
        if has_answers:
            lead = (
                "%s의 정답과 응모 방법·마감일을 정리했습니다. 주최는 %s, 마감은 %s, 경품은 %s입니다. "
                "아래 카드의 정답을 복사해 참여 링크에서 제출하세요."
                % (subject, who, when_text, prize)
            )
        else:
            lead = (
                "%s의 응모 방법과 마감일을 정리했습니다. 정답을 고르는 퀴즈가 아니라 설문·투표로 참여하며, "
                "주최는 %s, 마감은 %s, 경품은 %s입니다."
                % (subject, who, when_text, prize)
            )
        faq_items = quiz_faq(item)
        faq_section = faq_html(
            faq_items, "자주 묻는 질문(FAQ)",
            link_label=item.get("link_label") or "참여 링크 열기",
        )
    else:
        region = (item.get("region") or "").strip()
        in_title = bool(region) and (region in title_text)
        # 제목 앞에 지역을 붙여 검색어('안양 창업', '경기 마을기업')와 붙게 합니다. '전국'은 붙이지 않습니다.
        prefix = "[%s] " % region if region and region != "전국" and not in_title else ""
        region_word = ("%s " % region) if region and not in_title else ""
        page_title = "%s%s 신청방법 · 지원금액 · 마감일 - 지원금줍줍" % (prefix, title_text)
        h1 = "%s 지원 대상·지원금액·신청 방법·마감일" % title_text
        page_desc = clip(
            "%s%s · 마감일: %s · 지원금액: %s · 대상: %s · 신청방법: %s"
            % (region_word, title_text, when_text,
               clip(item.get("amount_tag") or "공고 참고", 22),
               clip(item.get("target") or "공고 참고", 34),
               clip(item.get("howto") or "공고 원문 참고", 46)),
            155,
        )
        lead = (
            "%s 공고입니다. 지원 대상·지원 금액·신청 방법·마감일을 공고 원문에서 확인해 정리했고, "
            "접수 마감은 %s입니다." % (item.get("org") or "주관 기관", when_text)
        )
        faq_items = grant_faq(item)
        faq_section = faq_html(
            faq_items,
            "신청 전 체크리스트 & 자주 묻는 질문(FAQ)",
            checklist=grant_checklist(item),
            link_label="접수처 링크 열기",
        )

    if len(page_title) > 66:
        # 사이트 이름은 검색결과에서 잘리기 쉬우니, 긴 제목에서는 사이트 이름을 빼고 키워드를 남깁니다.
        page_title = page_title.replace(" - 퀴즈줍줍", "").replace(" - 지원금줍줍", "")

    canonical = SITE.detail_url(item)
    og_image = SITE.base + "assets/og-cover.png"

    body_card = quiz_card(item, with_answer=False) if is_quiz else grant_card(item)
    # 상세 페이지에서는 목록으로 돌아가는 링크를 쓰지 않습니다(상대 경로가 달라짐).
    body_card = re.sub(r'<p class="card-more">.*?</p>', "", body_card, count=1, flags=re.S)
    # 상세 페이지는 위 <h1>이 제목 역할을 하므로 카드 안의 같은 제목(h2)은 뺍니다.
    body_card = re.sub(r'<h2 class="card-title">.*?</h2>', "", body_card, count=1, flags=re.S)
    if is_quiz:
        # 정답 행에는 복사 버튼을 붙입니다(정적 HTML + 작은 스크립트).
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

    article_ld = {
        "@type": "Article",
        "headline": title_text[:110],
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
    faq_ld = {
        "@type": "FAQPage",
        "@id": canonical + "#faq",
        "url": canonical,
        "inLanguage": "ko-KR",
        "mainEntity": [
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            }
            for question, answer, _link in faq_items
        ],
    }
    breadcrumb_ld = {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE.name, "item": SITE.base},
            {"@type": "ListItem", "position": 2, "name": title_text, "item": canonical},
        ],
    }
    ld = {"@context": "https://schema.org", "@graph": [article_ld, faq_ld, breadcrumb_ld]}

    if days < 0:
        status_note = (
            '<p class="snapshot">이 %s는 <strong>%s 마감</strong>되었습니다. '
            "지금 응모·신청 가능한 목록은 <a href=\"../\">%s 홈</a>에서 확인하세요.</p>"
            % ("이벤트" if is_quiz else "공고", short_date(item["_deadline"]), SITE.name)
        )
    else:
        status_note = (
            '<p class="snapshot">이 페이지는 %s 기준 정보입니다. %s 주최 측 사정으로 바뀔 수 있으니 '
            "이용 전 공식 페이지를 한 번 더 확인하세요.</p>"
            % (kdate(TODAY), "마감·경품은" if is_quiz else "마감·지원 내용은")
        )

    heading_html = '<h1 class="detail-h1">%s</h1>\n  <p class="detail-lead">%s</p>' % (esc(h1), esc(lead))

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
  {heading}
  {status}
  {card}
  {faq}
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
        heading=heading_html,
        status=status_note,
        card=body_card,
        faq=faq_section,
        related=related_html,
        script=DETAIL_SCRIPT,
    )


def build_details():
    out = ROOT / SITE.detail_dir
    out.mkdir(exist_ok=True)
    written = 0
    # 마감된 항목의 상세 페이지도 FAQ·구조화 데이터를 갖도록 전체 항목을 다시 씁니다.
    # (페이지는 지우지 않고, 지난 날짜의 '정답' 검색 유입을 계속 받습니다.)
    for item in SITE.items:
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
    print("  텔레그램 구독 버튼: %s" % (telegram_bot_url() or "준비 중(링크 미설정)"))
    print("  확인: %s  (정적 카드가 HTML에 들어갔는지 브라우저 '페이지 소스 보기'로 확인)" % SITE.base)
