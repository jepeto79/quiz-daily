# 텔레그램 무료 알림 — 봇 만들고 켜기 (퀴즈줍줍)

퀴즈줍줍의 텔레그램 알림은 **서버도, 유료 서비스도, 결제도 없이** GitHub Actions 두 개로 돌아갑니다.
이 문서는 "봇 만들기 → 토큰 넣기 → 워크플로 켜기 → 사이트 버튼 켜기" 순서를 그대로 따라 할 수 있게 적었습니다.
**토큰만 넣으면 나머지는 이미 만들어져 있습니다.** (봇을 아직 만들지 않았기 때문에 사이트 배너는 지금 "텔레그램 알림 준비 중"으로 표시됩니다.)

```
사용자가 봇에게 /start
        │
        ▼  (10분마다)  telegram-sync.yml
   data/subscribers.json 에 chat_id 저장 + 환영 메시지
        │
        ▼  (매일 08:55 KST)  telegram-daily.yml
   data/events.json 에서 마감 임박 8건(오늘의 퀴즈·정답 포함) → 활성 구독자 전원에게 발송
```

관련 파일

| 파일 | 역할 |
|---|---|
| `scripts/telegram_bot.py` | 공통 로직 (표준 라이브러리만 사용 — 설치할 패키지 없음) |
| `docs/workflows/telegram-sync.yml` | 10분마다 구독자 수집 (→ `.github/workflows/telegram-sync.yml` 로 옮겨야 실행됨) |
| `docs/workflows/telegram-daily.yml` | 매일 08:55 KST 발송 (→ `.github/workflows/telegram-daily.yml`) |
| `data/subscribers.json` | 구독자 명단 (chat_id·활성 여부만) |
| `data/telegram_state.json` | getUpdates offset·마지막 발송일 |

---

## 1단계 — BotFather 로 봇 만들기 (3분, 무료)

1. 텔레그램에서 **@BotFather** 를 찾아 대화를 엽니다. (파란 체크 표시가 있는 공식 계정)
2. 아래를 차례로 보냅니다.

```
/newbot
```

3. 봇 표시 이름을 물으면 → `퀴즈줍줍` (사람에게 보이는 이름, 나중에 바꿀 수 있음)
4. 봇 사용자 이름(username)을 물으면 → `quiz_daily_bot` 처럼 **`_bot` 으로 끝나는, 아직 없는 이름**
   (이 이름이 곧 링크가 됩니다: `https://t.me/quiz_daily_bot`)
   ※ 지원금줍줍 봇(`@grant_daily_bot`)과 **다른 봇**입니다. 같은 토큰을 쓰면 두 사이트 알림이 섞입니다.
5. BotFather 가 주는 **토큰**을 복사합니다. 이런 모양입니다.

```
1234567890:AAExxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

> ⚠️ 토큰은 봇의 비밀번호입니다. 채팅·문서·저장소에 그대로 남기지 마세요. 새어 나가면 누구나 내 봇으로
> 메시지를 보낼 수 있습니다. 노출됐다면 BotFather 에게 `/revoke` 를 보내 새 토큰을 받으면 됩니다.

같이 해 두면 좋은 것 (선택, BotFather 에서)

```
/setdescription  → 퀴즈줍줍: 매일 아침 9시, 오늘의 퀴즈 정답과 응모 마감 임박 이벤트를 텔레그램으로. 무료
/setcommands     → start - 구독 시작 / stop - 구독 해지
/setuserpic      → assets/og-cover.png 올리기
```

---

## 2단계 — 토큰을 저장소 Secret 에 넣기

1. <https://github.com/jepeto79/quiz-daily/settings/secrets/actions/new> 를 엽니다.
   (저장소 → Settings → Secrets and variables → Actions → **New repository secret**)
2. **Name**: `TELEGRAM_BOT_TOKEN`  ← 대소문자·밑줄까지 정확히
3. **Secret**: 1단계에서 복사한 토큰 (지원금줍줍 토큰이 아니라 **퀴즈줍줍 봇의 토큰**)
4. **Add secret**

이 값은 워크플로 안에서만 쓰이고, 저장소 파일·로그에는 남지 않습니다.

---

## 3단계 — 워크플로 파일 2개 만들기

> 이 저장소는 Pickle 의 GitHub 연동에 **workflows 권한이 없어서** `.github/workflows/` 파일을 자동으로 push 할 수
> 없습니다(푸시가 거부됩니다). 그래서 이 두 파일만은 GitHub 웹에서 직접 만들어 주셔야 합니다. 한 번만 하면 됩니다.
> 내용은 저장소에 이미 들어 있으니 복사해서 붙여넣기만 하면 됩니다.

**① 구독자 수집 (10분마다)**

1. <https://github.com/jepeto79/quiz-daily/new/main?filename=.github/workflows/telegram-sync.yml> 를 엽니다.
   (안 열리면 저장소 → Add file → Create new file → 파일 이름 칸에 `.github/workflows/telegram-sync.yml`)
2. 내용 칸에 <https://raw.githubusercontent.com/jepeto79/quiz-daily/main/docs/workflows/telegram-sync.yml> 의 내용을
   전부 붙여넣습니다. (위 링크가 안 되면 저장소의 `docs/workflows/telegram-sync.yml` 파일 → **Raw** → 전체 복사)
3. **Commit changes** → Commit directly to the `main` branch.

**② 매일 발송 (08:55 KST)**

1. <https://github.com/jepeto79/quiz-daily/new/main?filename=.github/workflows/telegram-daily.yml>
2. <https://raw.githubusercontent.com/jepeto79/quiz-daily/main/docs/workflows/telegram-daily.yml> 의 내용을 붙여넣기
3. **Commit changes**

두 파일이 커밋되면 **Actions** 탭에 `telegram-sync`·`telegram-daily` 가 나타납니다.
(Actions 탭에서 처음 한 번 **I understand my workflows, go ahead and enable them** 을 눌러야 할 수 있습니다.)

---

## 4단계 — 제대로 도는지 확인

### (1) 토큰·봇 확인 — 내 컴퓨터에서

```bash
cd projects/quiz-daily
TELEGRAM_BOT_TOKEN='붙여넣은_토큰' python3 scripts/telegram_bot.py whoami
# [telegram] 봇 확인: @quiz_daily_bot (퀴즈줍줍)
```

### (2) 토큰 없이 메시지 모양만 보기

```bash
python3 scripts/telegram_bot.py --dry-run
```

지금 데이터로 만들 매일 발송 메시지와 환영 메시지를 그대로 출력하고 끝납니다. (텔레그램도 파일도 건드리지 않음)

### (3) 구독 수집 확인 — GitHub 에서

1. 저장소 → **Actions** → 왼쪽에서 **telegram-sync** → **Run workflow** → **Run workflow**
2. 로그에 `새 업데이트 없음 (offset 0)` 이 보이면 정상입니다. (`TELEGRAM_BOT_TOKEN 미설정` 이 보이면 2단계 실패)
3. 텔레그램에서 내 봇(`https://t.me/봇아이디`)을 열고 **시작(/start)** 을 누릅니다.
4. 최대 10분 뒤 다시 **Run workflow** → 로그에 `신규 구독자 +...` 가 찍히고, 텔레그램으로 환영 메시지가 옵니다.
5. 저장소의 `data/subscribers.json` 에 내 chat_id 가 `"active": true` 로 들어와 있으면 성공.

### (4) 발송 확인 — GitHub 에서

1. **Actions** → **telegram-daily** → **Run workflow** → `force` 를 체크(오늘 이미 보낸 경우 다시 보냄) → **Run workflow**
2. 로그에 `발송 완료: 성공 1, 실패 0, 차단 0` 이 보이고, 텔레그램으로 오늘의 퀴즈 정답과 마감 임박 8건이 옵니다.

### (5) 해지 확인

봇에게 `/stop` 을 보냅니다. → "구독을 해지했습니다" 답장, `subscribers.json` 의 내 항목이 `"active": false` 로 바뀝니다.
다시 받으려면 `/start`.

---

## 5단계 — 사이트에 구독 버튼 켜기

봇 사용자 이름이 정해졌으니, 사이트 배너의 "준비 중" 버튼을 진짜 링크로 바꿉니다.
`data/events.json` 의 `site` 안에 있는 값을 채우세요.

```json
"telegram_bot_url": "https://t.me/quiz_daily_bot",
```

또는 빌드할 때 환경변수로 한 번만:

```bash
cd projects/quiz-daily
TELEGRAM_BOT_URL='https://t.me/quiz_daily_bot' python3 build.py
```

그다음 평소처럼 배포합니다.

```bash
git add -A
git commit -m "feat: 퀴즈줍줍 텔레그램 무료 알림 구독 배너 링크 연결"
git push origin main && git push origin main:gh-pages
```

`python3 build.py` 출력의 `텔레그램 구독 버튼:` 줄이 `준비 중(링크 미설정)` 이 아니면 연결된 것입니다.

---

## 자주 막히는 곳

| 증상 | 원인 / 해결 |
|---|---|
| `401 Unauthorized` | 토큰 오타. BotFather 에서 다시 복사해 Secret 을 고칩니다. |
| `409 Conflict: terminated by other getUpdates request` | 같은 토큰으로 다른 곳(집 PC 등)에서 `sync` 를 돌리고 있음. 한 곳만 돌리세요. 또는 웹훅이 설정된 경우 — `curl "https://api.telegram.org/bot<토큰>/deleteWebhook"` |
| `TELEGRAM_BOT_TOKEN 미설정 — sync 를 건너뜁니다` | Secret 이름이 다르거나 2단계를 안 함. 워크플로가 실패하지 않고 넘어가도록 일부러 이렇게 만들었습니다. |
| 지원금줍줍 알림과 섞임 | 두 저장소에 **같은 토큰**을 넣은 경우입니다. 퀴즈줍줍에는 퀴즈 봇 토큰을 넣으세요. |
| 정해진 시각에 안 옴 | GitHub 의 cron 은 무료 러너가 붐빌 때 **5~30분 늦게** 실행될 수 있습니다. "9시쯤"으로 이해하세요. |
| 며칠 뒤 스케줄이 멈춤 | 공개 저장소의 스케줄 워크플로는 **60일간 저장소 활동(커밋)이 없으면 자동 비활성화**됩니다. 이 저장소는 퀴즈 데이터를 계속 커밋하므로 해당 없음. Actions 탭에서 다시 켤 수 있습니다. |
| 메시지가 4096자를 넘음 | 스크립트가 8건·약 2,000자로 잘라 보냅니다. 항목이 늘면 `MAX_ITEMS` 조정. |
| 발송이 실패로 끝남 | Actions 로그의 `발송 실패 ...: <설명>` 확인. 403(차단)은 해당 구독자를 자동 비활성화하고 실패로 치지 않습니다. |

---

## 개인정보·보안 메모

- 저장하는 것은 **chat_id 하나**입니다. 이름·전화번호·메일은 받지도 저장하지도 않습니다. (로그에도 chat_id 를 가려서 남깁니다)
- `/stop` 을 보내면 `active:false` 로 바뀌어 다음 날부터 발송되지 않습니다. 다시 받으려면 `/start`.
- ⚠️ 이 저장소는 **공개(public)** 라서 `data/subscribers.json` 의 chat_id 는 누구나 볼 수 있습니다. chat_id 만으로
  메시지를 보낼 수는 없지만(토큰 필요), 신경 쓰이면 구독자 명단을 비공개 저장소나 Actions 아티팩트로 옮기는 편이
  좋습니다. 옮길 때는 `scripts/telegram_bot.py` 의 `SUBS_PATH`/`STATE_PATH` 두 줄만 바꾸면 됩니다.
- 토큰은 저장소에 커밋하지 않습니다. Secret 과 환경변수로만 씁니다.
- 실제 발송은 구독자가 생긴 뒤에만 일어납니다. 첫 실행은 토큰이 없어도 실패하지 않고 "미설정" 로그만 남깁니다.
