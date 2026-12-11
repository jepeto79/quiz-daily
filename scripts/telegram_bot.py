#!/usr/bin/env python3
"""퀴즈줍줍 — 텔레그램 무료 알림 봇 (표준 라이브러리만 사용, 의존성 없음)

무엇을 하나
  sync   : 텔레그램 getUpdates 를 offset 기반으로 폴링해 새 구독자 chat_id 를
           data/subscribers.json 에 추가하고, /stop 을 보낸 사람은 active:false 로 바꾼다.
           새 구독자에게는 환영 메시지를 보낸다. offset 은 data/telegram_state.json 에 남긴다.
  daily  : data/events.json 에서 마감이 가까운 순으로 최대 8건(오늘의 퀴즈·정답·응모 마감 임박)을
           골라 활성 구독자 전원에게 보낸다.
  whoami : 토큰이 살아 있는지, 어느 봇인지 확인한다.

사용법
  python3 scripts/telegram_bot.py --dry-run        # 토큰 없이 보낼 메시지 미리보기 (샘플 출력 후 종료)
  python3 scripts/telegram_bot.py sync             # 구독자 수집 (10분마다 워크플로가 실행)
  python3 scripts/telegram_bot.py daily            # 매일 08:55 KST 발송
  python3 scripts/telegram_bot.py daily --force    # 오늘 이미 보냈어도 한 번 더
  TELEGRAM_BOT_TOKEN=... python3 scripts/telegram_bot.py whoami

토큰
  환경변수 TELEGRAM_BOT_TOKEN 으로만 읽는다. 저장소에 절대 커밋하지 않는다.
  토큰이 없으면 "미설정" 로그만 남기고 정상 종료(exit 0)한다. 워크플로가 실패하지 않게 하기 위해서다.
"""
import argparse
import html
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
QUIZZES_PATH = DATA / "events.json"
SUBS_PATH = DATA / "subscribers.json"
STATE_PATH = DATA / "telegram_state.json"

KST = timezone(timedelta(hours=9))
WEEKDAY = ["월", "화", "수", "목", "금", "토", "일"]
API = "https://api.telegram.org/bot%s/%s"
TEXT_LIMIT = 4096          # 텔레그램 sendMessage 한 건의 최대 글자 수
BUDGET = 3800              # 여유를 두고 이 안에서 자른다
MAX_ITEMS = 8              # 한 번에 보내는 이벤트 수
BENEFIT_CLIP = 80          # 지원 내용은 앞부분만
HOWTO_CLIP = 60             # 참여 방법은 앞부분만


# ---------------------------------------------------------------- 공통
class TelegramError(Exception):
    def __init__(self, code, description, retry_after=None):
        super().__init__("%s %s" % (code, description))
        self.code = code
        self.description = description
        self.retry_after = retry_after


def log(message):
    print("[telegram] %s" % message, flush=True)


def today_kst():
    return datetime.now(KST).date()


def now_iso():
    return datetime.now(KST).replace(microsecond=0).isoformat()


def load_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text("utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit("%s 를 읽을 수 없습니다: %s" % (path, exc))


def save_json(path, payload):
    """내용이 바뀌었을 때만 쓴다. 워크플로의 불필요한 커밋을 막는다."""
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    old = path.read_text("utf-8") if path.exists() else None
    if old != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
        return True
    return False


def token():
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()


def api(method, payload=None):
    """텔레그램 Bot API 호출. 실패하면 TelegramError."""
    tok = token()
    if not tok:
        raise TelegramError(0, "TELEGRAM_BOT_TOKEN 미설정")
    body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
    req = request.Request(API % (tok, method), data=body,
                          headers={"Content-Type": "application/json"}, method="POST")
    try:
        with request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        raise TelegramError(exc.code, parsed.get("description") or raw[:200] or exc.reason,
                            (parsed.get("parameters") or {}).get("retry_after"))
    except error.URLError as exc:
        raise TelegramError(0, "연결 실패: %s" % exc.reason)
    if not data.get("ok"):
        raise TelegramError(data.get("error_code") or 0, data.get("description") or "unknown")
    return data.get("result")


def send_message(chat_id, text, preview=False):
    """HTML 모드로 보내고, 텔레그램이 HTML 을 거부하면 일반 텍스트로 한 번 더 시도한다."""
    payload = {
        "chat_id": chat_id,
        "text": text[:TEXT_LIMIT],
        "parse_mode": "HTML",
        "disable_web_page_preview": not preview,
    }
    try:
        return api("sendMessage", payload)
    except TelegramError as exc:
        if exc.code == 400 and "parse" in (exc.description or "").lower():
            payload.pop("parse_mode", None)
            return api("sendMessage", payload)
        raise


# ---------------------------------------------------------------- 데이터
def load_quizzes():
    if not QUIZZES_PATH.exists():
        raise SystemExit("data/events.json 이 없습니다.")
    raw = load_json(QUIZZES_PATH, {})
    site = raw.get("site") or {}
    site_url = (site.get("base_url") or site.get("url") or "https://jepeto79.github.io/quiz-daily/").rstrip("/") + "/"
    items = raw.get("events") or []
    for item in items:
        item["_deadline"] = parse_date(item.get("deadline"))
    alive = sorted(
        (i for i in items if i["_deadline"] >= today_kst()),
        key=lambda i: (i["_deadline"], i.get("title") or ""),
    )
    return site, site_url, alive


def parse_date(text):
    try:
        y, m, d = (int(x) for x in str(text)[:10].split("-"))
        return date(y, m, d)
    except (ValueError, TypeError):
        return date(1999, 1, 1)


def short_date(d):
    return "%d.%d(%s)" % (d.month, d.day, WEEKDAY[d.weekday()])


def kdate(d):
    return "%d월 %d일(%s)" % (d.month, d.day, WEEKDAY[d.weekday()])


def dday(d):
    days = (d - today_kst()).days
    return "오늘" if days == 0 else "D-%d" % days


def one_line(text, limit):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ---------------------------------------------------------------- 메시지
def day_label(d):
    return "%d월 %d일(%s)" % (d.month, d.day, WEEKDAY[d.weekday()])


def answer_line(item):
    """메시지에 넣을 정답 한 줄. 여러 문항이면 하나만 보여 주지 않고 개수만 알린다(잘린 정답 오해 방지)."""
    answers = item.get("answers") or []
    if not answers:
        return "정답 없음 · 설문·투표형"
    if len(answers) == 1:
        return "정답: %s" % one_line(answers[0].get("value"), 60)
    return "정답 %d문항 (아래 링크에서 정답 복사)" % len(answers)


def build_daily_message(site, site_url, alive, limit=MAX_ITEMS):
    today = today_kst()
    picked = alive[:limit]
    if not picked:
        return None
    head = ("🎁 <b>%s</b> · %s\n오늘의 퀴즈 정답과 응모 마감이 임박한 이벤트 <b>%d건</b>입니다."
            % (html.escape(site.get("name") or "퀴즈줍줍"), day_label(today), len(picked)))
    foot = ("\n\n전체 목록: %s\n구독 해지: /stop" % site_url)
    blocks = []
    for idx, item in enumerate(picked, start=1):
        dead = item["_deadline"]
        clock = item.get("deadline_time") or "23:59"
        lines = [
            "<b>%d. %s · %s %s 마감</b>" % (idx, dday(dead), short_date(dead), clock),
            "<b>%s</b>" % html.escape(one_line(item.get("title"), 120)),
            answer_line(item),
        ]
        howto = one_line(item.get("howto"), HOWTO_CLIP)
        if howto:
            lines.append("참여: %s" % html.escape(howto))
        lines.append('<a href="%s">정답·참여 방법 보기</a>'
                     % html.escape(item_detail_url(site_url, item), quote=True))
        blocks.append("\n".join(lines))

    text = head
    used = 0
    for block in blocks:
        if len(text) + len(block) + 2 + len(foot) > BUDGET and used > 0:
            break
        text += "\n\n" + block
        used += 1
    text += foot
    return text[:TEXT_LIMIT]


def item_detail_url(site_url, item):
    return "%sq/%s.html" % (site_url, item.get("id"))


def welcome_text(site_url):
    return (
        "안녕하세요! <b>퀴즈줍줍</b> 알림 봇입니다.\n"
        "매일 아침 9시, 오늘의 퀴즈 정답과 응모 마감이 임박한 이벤트를 보내 드립니다. 무료입니다.\n\n"
        "· 보내는 내용: 퀴즈·이벤트 이름, 정답(여러 문항이면 개수), 참여 방법, 마감일, 정답 페이지 링크\n"
        "· 저장하는 정보: 이 대화의 chat_id 하나뿐입니다. 이름·전화번호는 받지 않습니다.\n"
        "· 그만 받으려면 /stop 을 보내 주세요. 바로 발송이 멈춥니다.\n\n"
        "지금 응모 가능한 목록: %s" % site_url
    )


def stop_text(site_url):
    return ("구독을 해지했습니다. 오늘부터 알림이 오지 않습니다.\n"
            "다시 받으려면 /start 를 보내 주세요.\n%s" % site_url)


# ---------------------------------------------------------------- 구독자
def load_subs():
    data = load_json(SUBS_PATH, {"subscribers": []})
    data.setdefault("subscribers", [])
    return data


def find_sub(subs, chat_id):
    for sub in subs["subscribers"]:
        if int(sub.get("chat_id")) == int(chat_id):
            return sub
    return None


def upsert_sub(subs, chat):
    """구독자 추가/갱신. 저장하는 것은 chat_id 와 상태·시각뿐이다.
    이름·사용자명 같은 정보는 받아도 저장하지 않는다(개인정보 최소 수집).
    (구독자, 신규 여부, 다시 켠 여부)를 돌려준다."""
    chat_id = chat.get("id")
    sub = find_sub(subs, chat_id)
    is_new = sub is None
    if is_new:
        sub = {"chat_id": chat_id, "active": True, "joined_at": now_iso(), "last_seen": now_iso()}
        subs["subscribers"].append(sub)
    reactivated = False
    if not sub.get("active"):
        sub["active"] = True
        sub["reactivated_at"] = now_iso()
        reactivated = True
    sub["last_seen"] = now_iso()
    return sub, is_new, reactivated


def mask(chat_id):
    """로그에는 chat_id 를 그대로 남기지 않는다."""
    text = str(chat_id)
    return text[:3] + "***" + text[-2:] if len(text) > 6 else "***"


# ---------------------------------------------------------------- 명령
def cmd_sync():
    subs = load_subs()
    state = load_json(STATE_PATH, {"offset": 0})
    offset = int(state.get("offset") or 0)
    site, site_url, _alive = load_quizzes()

    updates = api("getUpdates", {"offset": offset, "timeout": 0, "allowed_updates": ["message"]})
    if not updates:
        log("새 업데이트 없음 (offset %d)" % offset)
        return 0

    added = stopped = 0
    for update in updates:
        state["offset"] = int(update["update_id"]) + 1
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            continue
        text = (message.get("text") or "").strip()
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

        if command in ("/start", "/help", "/구독"):
            sub, is_new, reactivated = upsert_sub(subs, chat)
            if is_new or reactivated or command == "/help":
                try:
                    send_message(chat_id, welcome_text(site_url))
                except TelegramError as exc:
                    log("환영 메시지 실패 %s: %s" % (mask(chat_id), exc))
                    if exc.code == 403:
                        sub["active"] = False
                    continue
            if is_new:
                added += 1
                log("신규 구독자 +%s" % mask(chat_id))
            elif reactivated:
                added += 1
                log("구독 재개 +%s" % mask(chat_id))
        elif command in ("/stop", "/중지", "/해지"):
            sub = find_sub(subs, chat_id)
            if sub is None:
                log("구독하지 않은 chat 에서 /stop: %s" % mask(chat_id))
                continue
            if sub.get("active"):
                sub["active"] = False
                sub["stopped_at"] = now_iso()
                stopped += 1
                log("구독 해지 -%s" % mask(chat_id))
            try:
                send_message(chat_id, stop_text(site_url))
            except TelegramError as exc:
                log("해지 안내 실패 %s: %s" % (mask(chat_id), exc))
        else:
            log("무시한 메시지 %s: %r" % (mask(chat_id), text[:40]))

    state["updated_at"] = now_iso()
    subs["updated_at"] = now_iso()
    save_json(SUBS_PATH, subs)
    save_json(STATE_PATH, state)
    active = sum(1 for s in subs["subscribers"] if s.get("active"))
    log("동기화 완료: 신규 %d, 해지 %d, 활성 구독자 %d" % (added, stopped, active))
    return 0


def cmd_daily(force=False):
    state = load_json(STATE_PATH, {"offset": 0})
    today = today_kst().isoformat()
    if state.get("last_daily") == today and not force:
        log("오늘(%s) 이미 발송했습니다. --force 로 다시 보낼 수 있습니다." % today)
        return 0

    site, site_url, alive = load_quizzes()
    text = build_daily_message(site, site_url, alive)
    if text is None:
        log("발송할 이벤트가 없습니다 (마감 지난 항목만 있음).")
        return 0

    subs = load_subs()
    active = [s for s in subs["subscribers"] if s.get("active")]
    if not active:
        log("활성 구독자가 없습니다. 사이트에 구독 안내만 노출된 상태입니다.")
        state["last_daily"] = today
        save_json(STATE_PATH, state)
        return 0

    sent = failed = blocked = 0
    for sub in active:
        try:
            send_message(sub["chat_id"], text)
            sent += 1
        except TelegramError as exc:
            if exc.code == 403:
                sub["active"] = False
                sub["blocked_at"] = now_iso()
                blocked += 1
                log("차단/해지된 대화 비활성화: %s" % mask(sub["chat_id"]))
            else:
                failed += 1
                log("발송 실패 %s: %s" % (mask(sub["chat_id"]), exc))
                if exc.code == 429 and exc.retry_after:
                    time.sleep(min(int(exc.retry_after), 30))
        time.sleep(0.05)  # 초당 30건 제한 여유

    state["last_daily"] = today
    state["last_daily_count"] = sent
    state["updated_at"] = now_iso()
    subs["updated_at"] = now_iso()
    save_json(STATE_PATH, state)
    save_json(SUBS_PATH, subs)
    log("발송 완료: 성공 %d, 실패 %d, 차단 %d" % (sent, failed, blocked))
    return 0 if failed == 0 else 1


def cmd_whoami():
    me = api("getMe")
    log("봇 확인: @%s (%s)" % (me.get("username"), me.get("first_name")))
    return 0


def cmd_dry_run():
    site, site_url, alive = load_quizzes()
    text = build_daily_message(site, site_url, alive)
    print("=" * 60)
    print("[미리보기 1] 매일 아침 발송 메시지 (HTML 모드, %d자)"
          % (len(text) if text else 0))
    print("=" * 60)
    print(text or "(마감이 남은 이벤트가 없습니다)")
    print()
    print("=" * 60)
    print("[미리보기 2] 새 구독자에게 보내는 환영 메시지")
    print("=" * 60)
    print(welcome_text(site_url))
    print()
    log("dry-run 완료 — 토큰 없이 메시지만 만들었습니다. 파일도 텔레그램도 건드리지 않았습니다.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="퀴즈줍줍 텔레그램 봇", add_help=True)
    parser.add_argument("command", nargs="?", choices=["sync", "daily", "whoami", "dry-run"],
                        help="sync | daily | whoami | dry-run")
    parser.add_argument("--dry-run", action="store_true", help="토큰 없이 메시지 미리보기")
    parser.add_argument("--force", action="store_true", help="daily: 오늘 이미 보냈어도 다시 발송")
    args = parser.parse_args(argv)

    if args.dry_run or args.command == "dry-run":
        return cmd_dry_run()

    command = args.command or "sync"
    if not token():
        log("TELEGRAM_BOT_TOKEN 미설정 — %s 를 건너뜁니다. (봇을 만들고 저장소 Secret 에 넣으면 바로 돌아갑니다.)" % command)
        return 0

    try:
        if command == "sync":
            return cmd_sync()
        if command == "daily":
            return cmd_daily(force=args.force or os.environ.get("TELEGRAM_FORCE") == "true")
        return cmd_whoami()
    except TelegramError as exc:
        log("텔레그램 오류: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
