# 🎁 퀴즈줍줍 (quiz-daily)

공공기관 퀴즈·무료 이벤트·앱테크 **오늘의 정답**을 마감 임박순으로 정리하는 정적 사이트입니다.
서버·DB·빌드 과정이 없어서 **`data/events.json` 파일만 고치고 push하면 사이트가 바로 바뀝니다.**

```
quiz-daily/
├─ index.html          화면 뼈대(SEO·Open Graph·AdSense 자리·뉴스레터 자리 포함)
├─ style.css           디자인(모바일 우선 → 720px 이상 2단)
├─ app.js              events.json 을 읽어 카드 목록·탭·검색·D-day·정답 복사 처리
├─ build.py            ★ 정적 SEO 빌드: 목록을 HTML에 심고, 정답 상세 페이지·sitemap·RSS 생성
├─ data/events.json    ★ 매일 갱신하는 데이터 파일 (여기만 고치면 됩니다)
├─ q/                  이벤트별 정답 상세 페이지 (build.py가 생성, 날짜별로 쌓임 — FAQ·구조화 데이터 포함)
├─ scripts/telegram_bot.py 텔레그램 알림 봇 (구독자 수집·매일 발송, 표준 라이브러리만)
├─ docs/telegram-setup.md  ★ 텔레그램 봇 켜는 순서 (BotFather → Secret → 워크플로 2개)
├─ docs/workflows/     GitHub Actions 워크플로 원본 (웹에서 .github/workflows/ 로 옮겨야 실행)
├─ about.html          사이트 소개 (애드센스 심사에 필요한 소개·운영 원칙)
├─ privacy.html        개인정보처리방침
├─ 404.html            없는 주소 안내 페이지
├─ feed.xml            RSS (네이버·다음 검색 제출용)
├─ sitemap.xml         검색엔진용 사이트맵 (build.py가 자동 갱신)
├─ robots.txt          크롤링 허용 + 사이트맵 위치
└─ README.md           이 문서
```

---

## 0. 데이터를 고친 뒤에는 항상 `python3 build.py`

```bash
git -C . pull --rebase            # 다른 곳에서 바뀐 내용 먼저 받기
python3 build.py                  # ★ 필수
git add -A && git commit -m "data: 오늘 정답 갱신"
git push origin main && git push origin main:gh-pages
```

`build.py`가 하는 일:
1. `data/events.json`의 8건을 **index.html 안에 정적 HTML로 심습니다.** 자바스크립트를 실행하지 않는 검색로봇(네이버 예티 등)도 정답·마감일을 읽을 수 있게 하려는 것입니다. (화면에서는 app.js가 그 위에 다시 그립니다 — 사용자에게는 그대로입니다.)
2. `<title>`·description·JSON-LD 구조화 데이터를 오늘 날짜로 바꿉니다.
3. `q/{id}.html` 상세 페이지를 만듭니다. **한 번 만든 페이지는 지우지 않습니다.** 날짜별 정답 기록이 검색 유입 자산이 됩니다.
   - 제목·설명에 날짜·서비스명·`정답·응모방법·마감일` 키워드, 본문에 `h1`과 **자주 묻는 질문(FAQ)** 을 넣습니다.
   - `FAQPage`·`BreadcrumbList` JSON-LD를 함께 넣어 검색결과에 질문이 노출될 수 있게 합니다.
   - FAQ 문항은 `data/events.json` 의 실제 값(정답·참여 방법·마감·발표·경품·확인 기록)만으로 만듭니다. 데이터에 없는 사실은 넣지 않습니다.
4. `sitemap.xml`·`feed.xml`을 다시 씁니다.
5. 상단 **텔레그램 구독 배너**를 다시 그립니다. 봇 주소가 없으면 "준비 중" 버튼으로 둡니다(링크를 지어내지 않음).

확인: `python3 build.py --check` (파일을 쓰지 않고 점검만).

---

## 1. 처음 한 번만: GitHub 저장소 만들고 Pages 켜기

1. <https://github.com/new> 에서 저장소를 하나 만듭니다.
   - 이름 예시: `quiz-daily`
   - **Public** (GitHub Pages 무료 사용 조건) / README·.gitignore·license는 추가하지 않아도 됩니다.
2. 이 폴더의 파일을 **저장소 루트**에 그대로 올립니다. (`index.html`이 루트에 있어야 합니다.)

   ```bash
   cd quiz-daily
   git init
   git add .
   git commit -m "feat: 퀴즈줍줍 첫 배포"
   git branch -M main
   git remote add origin https://github.com/jepeto79/quiz-daily.git
   git push -u origin main
   ```

3. 저장소 → **Settings → Pages**
   - Source: **Deploy from a branch**
   - Branch: **main** / 폴더: **/(root)** → **Save**
4. 1~2분 뒤 `https://jepeto79.github.io/quiz-daily/` 에서 열립니다.

> 주소를 바꾸고 싶다면(예: 저장소 이름을 `quiz`로) 아래 3곳의 주소를 함께 바꾸세요.
> `index.html`의 `canonical`·`og:url`, `sitemap.xml`의 `<loc>`, `robots.txt`의 `Sitemap:`.

### (선택) 내 도메인 붙이기

저장소에 `CNAME` 파일을 만들고 도메인만 한 줄 적습니다(예: `quiz.example.com`).
그다음 도메인 DNS에서 CNAME → `jepeto79.github.io` 로 연결하고, Settings → Pages → Custom domain 에 같은 도메인을 넣습니다.

---

## 2. 매일 하는 일: 데이터 갱신 → push

1. 새 이벤트를 찾아 `data/events.json`의 `events` 배열에 객체를 추가합니다.
2. `site.updated_at`을 현재 시각으로 바꿉니다. (화면 상단 "정답 업데이트" 표시에 쓰입니다.)
3. 끝난 이벤트는 **지우지 않아도 됩니다.** 마감일이 지나면 화면에서 자동으로 빠집니다.

   ```bash
   git add data/events.json
   git commit -m "data: 2026-12-11 퀴즈 업데이트"
   git push
   ```

4. 1~2분 뒤 사이트에 반영됩니다. (GitHub Pages 캐시 때문에 최대 몇 분 걸릴 수 있습니다.)

> **피클에게 매일 맡기는 경우**: “매일 아침 7시에 퀴즈줍줍 events.json 갱신해서 push해 줘”라고 하면
> 예약 작업(scheduled action)으로 같은 흐름을 자동 실행할 수 있습니다.
> 이때 지켜야 할 규칙은 아래 3번의 **정답 검증 원칙**과 같습니다.

### 이벤트 객체 형식

```json
{
  "id": "food-trace-quiz-2026-12",
  "category": "public",
  "title": "식품이력 퀴즈 — 이력제품 찾아보자!",
  "org": "식품안전정보원",
  "deadline": "2026-12-14",
  "deadline_time": "23:59",
  "announce": "12월 18일 · 당첨자 개별 연락",
  "prize": "아이스 아메리카노 모바일 쿠폰 · 100명 추첨",
  "howto": "네이버폼에 정답과 이름·연락처를 제출",
  "type": "quiz",
  "question": "다음 중 체중조절용조제식 제품은?",
  "answers": [{ "label": "정답", "value": "① 948012220271031" }],
  "answer_note": "정답 근거 한 줄",
  "url": "https://naver.me/F93CBfZg",
  "link_label": "정답 제출하기",
  "source": "식품안전정보원 공지",
  "source_url": "https://www.tfood.go.kr/...",
  "verified": "2026-12-10 · 공식 공지에서 확인"
}
```

| 필드 | 설명 |
| --- | --- |
| `id` | 겹치지 않는 값(영문·숫자·하이픈). 카드 앵커로도 쓰입니다. |
| `category` | `public`(공공기관 퀴즈) · `apptech`(앱테크·금융) · `free`(무료 이벤트) |
| `deadline` | `YYYY-MM-DD`. **D-day 계산과 정렬 기준**입니다. |
| `answers` | 여러 개 넣으면 카드에 여러 줄로 나오고 줄마다 복사 버튼이 붙습니다. 설문형은 빈 배열(`[]`). |
| `answer_note` | 정답 근거·주의사항. 정답이 없으면 이 자리에 참여 방법을 적습니다. |
| `url` | "바로 참여하기" 버튼 링크(응모 폼·공식 페이지). |
| `verified` | 언제 무엇을 확인했는지. 독자가 신뢰를 판단하는 근거입니다. |

### 정답 검증 원칙 (신뢰가 이 사이트의 상품입니다)

- **공식 페이지 우선**: 기관 공지·응모 폼에서 기간·경품·보기를 직접 확인합니다.
- **정답은 2곳 이상 대조**: 공식 페이지에 없는 정답(앱테크 등)은 서로 다른 출처 2곳이 같은 답을 낼 때만 싣습니다.
- 확인하지 못한 정답은 비워 두고 `answer_note`에 “공식 페이지에서 확인”이라 적습니다. **추측으로 채우지 않습니다.**
- 마감이 지난 이벤트는 화면에서 자동 제외되므로, 데이터에 남겨 두어도 됩니다.

---

## 3. 광고(Google AdSense) 붙이기

1. <https://adsense.google.com> 에서 사이트(`https://jepeto79.github.io/quiz-daily/`)를 등록하고 승인을 받습니다.
   - 승인 전에 ① 소개·개인정보처리방침·문의 같은 기본 페이지가 있고 ② 글이 충분하며 ③ 매일 갱신되는 것이 유리합니다.
2. `index.html`의 `<head>` 안에 AdSense 스크립트를 넣습니다.

   ```html
   <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-XXXXXXXXXXXXXXXX" crossorigin="anonymous"></script>
   ```

3. `index.html`의 **광고 1 / 광고 2** 주석을 풀고 `ca-pub-…`(게시자 ID)와 `data-ad-slot`(광고 단위 ID)을 채웁니다.
4. 광고 단위는 **반응형(auto)** 으로 만들면 이 레이아웃에 그대로 맞습니다.

> 광고가 붙기 전에는 점선 자리(placeholder)만 보이고 방문자에게는 빈 공간으로 보입니다.
> 처음 며칠은 광고 없이 운영하며 트래픽을 만든 뒤 신청하는 편이 승인에 유리합니다.

### 개인정보처리방침 (AdSense 승인·쿠키 고지에 필요)

AdSense는 쿠키를 사용하므로 아래 내용을 담은 `privacy.html`을 만들어 푸터에 링크하는 것을 권합니다.
(수집 항목: 접속 로그·쿠키 / 목적: 광고·통계 / 제3자: Google / 거부 방법: 브라우저 쿠키 설정)

---

## 4. 뉴스레터 붙이기

폼은 이미 자리와 검증 로직이 있습니다. **서비스만 골라 연결하면 됩니다.**

| 서비스 | 무료 한도 | 연결 방법 |
| --- | --- | --- |
| **Buttondown** | 구독자 100명까지 무료 | 대시보드 → Embed → form `action` 주소를 복사 |
| **Stibee** | 500명까지 무료(국내) | 주소록 → 구독 폼 → 폼 action·input name 복사 |
| **Mailchimp** | 500명까지 무료 | Audience → Signup forms → Embedded form 코드 |

1. `index.html`의 `newsletterForm` 에서
   ```html
   <form class="nl-form" id="newsletterForm" action="https://buttondown.email/api/emails/embed-subscribe/아이디" method="post">
   ```
   처럼 `action`을 채웁니다.
2. `app.js`의 뉴스레터 submit 핸들러에서 `event.preventDefault()` 줄을 지우면 실제 전송됩니다.
   (구독 전에 감사 문구를 보여 주고 싶다면 그대로 두고 `action`만 채워도 됩니다.)
3. `nlNote` 문구를 “구독 확인 메일을 보냈습니다” 등으로 바꿉니다.

---

## 5. 텔레그램 알림 (무료, 서버 없음)

매일 아침 9시에 오늘의 퀴즈 정답과 마감 임박 이벤트를 텔레그램으로 보내는 파이프라인이 들어 있습니다.
**봇만 만들면 켜집니다.** 순서는 [`docs/telegram-setup.md`](docs/telegram-setup.md) 에 3분 단위로 적어 두었습니다.

1. BotFather 에서 `/newbot` → 봇 이름 `퀴즈줍줍`, 사용자 이름 `quiz_daily_bot` → **토큰 복사**
2. 저장소 → Settings → Secrets and variables → Actions → `TELEGRAM_BOT_TOKEN` 등록
3. GitHub 웹에서 워크플로 2개 만들기 (Pickle 의 GitHub 연동에는 workflows 권한이 없어 웹에서 직접 만듭니다)
   `docs/workflows/telegram-sync.yml` → `.github/workflows/telegram-sync.yml`
   `docs/workflows/telegram-daily.yml` → `.github/workflows/telegram-daily.yml`
4. `data/events.json` 의 `site.telegram_bot_url` 에 `https://t.me/quiz_daily_bot` 를 넣고 `python3 build.py` → 배너 활성화

토큰이 없으면 워크플로는 실패하지 않고 "미설정" 로그만 남깁니다. 메시지 미리보기는 `python3 scripts/telegram_bot.py --dry-run`.

---

## 6. 검색 유입 세팅 (선택이지만 효과가 큽니다)

1. [Google Search Console](https://search.google.com/search-console) → URL 접두어에 사이트 주소 등록 → 소유 확인(HTML 태그를 `index.html` head에 붙임).
2. **Sitemaps**에 `sitemap.xml` 제출.
3. [네이버 서치어드바이저](https://searchadvisor.naver.com) → 사이트 등록 → `robots.txt` 확인 → 사이트맵 제출.
4. 색인 요청 후 2~7일이면 “공공기관 퀴즈 정답” 계열 검색에 잡히기 시작합니다.

### 제목·설명은 매일 손보세요

`index.html`의 `<title>`과 `description`에 날짜와 대표 키워드를 넣으면 클릭률이 올라갑니다.
예: `퀴즈줍줍 — 공공기관 퀴즈·앱테크 오늘의 정답 (2026.12.11)`

---

## 7. 운영 체크리스트

- [ ] 매일 오전 `events.json` 갱신 + `site.updated_at` 수정
- [ ] 마감 지난 이벤트가 화면에서 사라졌는지 확인(자동)
- [ ] 정답 오류 제보 채널(댓글·메일) 마련
- [ ] 주 1회: 새 기관 이벤트 2~3건 추가, 오래된 항목 정리
- [ ] 월 1회: AdSense 수익·방문자 수 확인, 제목·문구 A/B

## 8. 지켜야 할 선

- **응모 대행 금지**: 사이트는 정보 제공만 합니다. 방문자 개인정보를 받아 대신 응모하면 통신판매·개인정보 이슈가 생깁니다.
- **경품·기간은 주최 기관 기준**: 모든 카드에 출처 링크와 확인일을 남깁니다.
- **저작권**: 기사 본문·이미지를 그대로 옮기지 말고 사실(기간·경품·정답)만 요약합니다.
- **사칭 주의 문구 유지**: “응모·당첨은 무료, 비용 요구는 사기” 안내를 빼지 않습니다.

---

## 9. 로컬에서 확인하기

`index.html`을 더블클릭하면 브라우저 보안 정책 때문에 `data/events.json`을 읽지 못합니다.
아래처럼 간단한 서버로 엽니다.

```bash
cd quiz-daily
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000
```

## 10. 라이선스

코드(HTML/CSS/JS)는 자유롭게 사용·수정하세요. 각 기관의 상표·경품 이미지·기사 내용은 해당 권리자에게 있습니다.
