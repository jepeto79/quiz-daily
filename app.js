/* ==========================================================================
   퀴즈줍줍 — app.js
   data/events.json 을 읽어 카드 피드를 그립니다.
   - 카테고리 탭 / 검색 / 마감 임박순 정렬 / D-day 계산 / 정답 복사
   - 이벤트를 추가하려면 events.json 의 events 배열에 객체를 하나 더 넣으면 됩니다.
   ========================================================================== */
(function () {
  "use strict";

  var DATA_URL = "data/events.json";
  var CATEGORY_LABEL = { public: "공공기관 퀴즈", apptech: "앱테크·금융", free: "무료 이벤트" };

  var state = {
    events: [],
    category: "all",
    query: "",
    loaded: false
  };

  var el = {
    feed: document.getElementById("feed"),
    empty: document.getElementById("empty"),
    summary: document.getElementById("summary"),
    today: document.getElementById("todayLabel"),
    updated: document.getElementById("updatedLabel"),
    tabs: document.getElementById("tabs"),
    search: document.getElementById("search"),
    toast: document.getElementById("toast"),
    nlForm: document.getElementById("newsletterForm"),
    nlNote: document.getElementById("nlNote")
  };

  /* ---------- 날짜 도우미 (모두 한국 시간 기준) ---------- */

  function kstToday() {
    // 브라우저의 시간대와 상관없이 한국 날짜(YYYY-MM-DD)를 구합니다.
    var parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit"
    }).format(new Date());
    return parts; // en-CA 는 YYYY-MM-DD 형식
  }

  function toUTC(dateStr) {
    var p = String(dateStr).split("-").map(Number);
    return Date.UTC(p[0], (p[1] || 1) - 1, p[2] || 1);
  }

  function daysLeft(deadline, todayStr) {
    return Math.round((toUTC(deadline) - toUTC(todayStr)) / 86400000);
  }

  function formatDate(dateStr) {
    var p = String(dateStr).split("-").map(Number);
    var d = new Date(Date.UTC(p[0], (p[1] || 1) - 1, p[2] || 1));
    var week = ["일", "월", "화", "수", "목", "금", "토"][d.getUTCDay()];
    return (p[1] || "") + "." + (p[2] || "") + "(" + week + ")";
  }

  function formatStamp(iso) {
    if (!iso) return "";
    var p = String(iso).slice(0, 16).split(/[-T:]/).map(Number);
    if (p.length < 5) return "";
    return p[0] + ". " + p[1] + ". " + p[2] + ". " + pad(p[3]) + ":" + pad(p[4]);
  }

  function pad(n) { return (n < 10 ? "0" : "") + n; }

  function ddayLabel(days) {
    if (days === 0) return "오늘 마감";
    if (days > 0) return "D-" + days;
    return "마감";
  }

  function ddayClass(days) {
    if (days <= 0) return "dday dday--today";
    if (days <= 3) return "dday dday--hot";
    if (days <= 7) return "dday dday--soon";
    return "dday";
  }

  /* ---------- 문자열 안전 처리 ---------- */

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /* ---------- 카드 마크업 ---------- */

  function answerRows(ev) {
    var answers = Array.isArray(ev.answers) ? ev.answers : [];
    if (!answers.length) {
      return '<div class="answers"><p class="answer-note">' +
        esc(ev.answer_note || "정답이 없는 설문형 이벤트입니다.") +
        "</p></div>";
    }

    var rows = answers.map(function (a, idx) {
      return '<div class="answer-row">' +
        (a.label ? '<span class="answer-label">' + esc(a.label) + "</span>" : "") +
        '<span class="answer-value">' + esc(a.value) + "</span>" +
        '<button class="copy-btn" type="button" data-copy-id="' + esc(ev.id) + '" data-copy-idx="' + idx + '"' +
        ' aria-label="' + esc((a.label || "정답") + " 복사") + '">정답 복사</button>' +
        "</div>";
    }).join("");

    var note = ev.answer_note ? '<p class="answer-note">' + esc(ev.answer_note) + "</p>" : "";
    return '<div class="answers">' + rows + note + "</div>";
  }

  function cardHTML(ev, todayStr) {
    var days = daysLeft(ev.deadline, todayStr);
    var cat = CATEGORY_LABEL[ev.category] ? ev.category : "public";
    var sourceHTML = ev.source_url
      ? '<a href="' + esc(ev.source_url) + '" target="_blank" rel="noopener nofollow">' + esc(ev.source || "출처") + "</a>"
      : esc(ev.source || "");

    return '<article class="card" id="event-' + esc(ev.id) + '">' +
      '<div class="card-top">' +
        '<span class="chip chip--' + cat + '">' + esc(CATEGORY_LABEL[cat]) + "</span>" +
        '<span class="' + ddayClass(days) + '">' + ddayLabel(days) + "</span>" +
      "</div>" +
      '<h2 class="card-title">' + esc(ev.title) + "</h2>" +
      '<dl class="meta">' +
        "<dt>주최</dt><dd>" + esc(ev.org) + "</dd>" +
        '<dt>경품</dt><dd class="prize">' + esc(ev.prize) + "</dd>" +
        "<dt>발표</dt><dd>" + esc(ev.announce || "공지 참고") + "</dd>" +
      "</dl>" +
      '<p class="question">' + esc(ev.question || ev.howto) + "</p>" +
      answerRows(ev) +
      '<div class="card-foot">' +
        '<p class="deadline">마감 <strong>' + esc(formatDate(ev.deadline)) + " " + esc(ev.deadline_time || "23:59") + "</strong></p>" +
        '<a class="join-btn" href="' + esc(ev.url) + '" target="_blank" rel="noopener nofollow">' + esc(ev.link_label || "바로 참여하기") + "</a>" +
      "</div>" +
      '<p class="card-source">출처 ' + sourceHTML + " · " + esc(ev.verified || "") + "</p>" +
      '<p class="card-more"><a href="q/' + esc(ev.id) + '.html">정답 자세히 보기 &rsaquo;</a></p>' +
      "</article>";
  }

  /* ---------- 목록 계산 ---------- */

  function visibleEvents() {
    var todayStr = kstToday();
    var q = state.query.trim().toLowerCase();

    return state.events
      .filter(function (ev) { return daysLeft(ev.deadline, todayStr) >= 0; })
      .filter(function (ev) { return state.category === "all" || ev.category === state.category; })
      .filter(function (ev) {
        if (!q) return true;
        var hay = [ev.title, ev.org, ev.prize, ev.howto, ev.question]
          .concat((ev.answers || []).map(function (a) { return a.value; }))
          .join(" ")
          .toLowerCase();
        return hay.indexOf(q) !== -1;
      })
      .sort(function (a, b) { return toUTC(a.deadline) - toUTC(b.deadline); });
  }

  function updateCounts(todayStr) {
    var counts = { all: 0, public: 0, apptech: 0, free: 0 };
    state.events.forEach(function (ev) {
      if (daysLeft(ev.deadline, todayStr) < 0) return;
      counts.all += 1;
      if (counts[ev.category] != null) counts[ev.category] += 1;
    });
    Object.keys(counts).forEach(function (key) {
      var node = document.querySelector('[data-count="' + key + '"]');
      if (node) node.textContent = String(counts[key]);
    });
    return counts;
  }

  function render() {
    if (!state.loaded) return;

    var todayStr = kstToday();
    var list = visibleEvents();
    var counts = updateCounts(todayStr);

    el.feed.innerHTML = list.map(function (ev) { return cardHTML(ev, todayStr); }).join("");
    el.empty.hidden = list.length > 0;

    var todayCount = state.events.filter(function (ev) {
      return daysLeft(ev.deadline, todayStr) === 0;
    }).length;

    var next = state.events
      .filter(function (ev) { return daysLeft(ev.deadline, todayStr) > 0; })
      .sort(function (a, b) { return toUTC(a.deadline) - toUTC(b.deadline); })[0];

    var msg = "지금 응모 가능한 이벤트 <strong>" + counts.all + "건</strong>";
    if (todayCount) msg += " · 오늘 마감 <strong>" + todayCount + "건</strong>";
    if (next) msg += " · 다음 마감 " + esc(formatDate(next.deadline));
    msg += " · 마감 임박순";
    el.summary.innerHTML = msg;
  }

  /* ---------- 정답 복사 ---------- */

  function findEvent(id) {
    for (var i = 0; i < state.events.length; i++) {
      if (state.events[i].id === id) return state.events[i];
    }
    return null;
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () {
        return fallbackCopy(text);
      });
    }
    return Promise.resolve(fallbackCopy(text));
  }

  var toastTimer = null;
  function toast(message) {
    el.toast.textContent = message;
    el.toast.classList.add("is-visible");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.toast.classList.remove("is-visible");
    }, 2000);
  }

  el.feed.addEventListener("click", function (event) {
    var btn = event.target.closest ? event.target.closest(".copy-btn") : null;
    if (!btn) return;

    var ev = findEvent(btn.getAttribute("data-copy-id"));
    var idx = Number(btn.getAttribute("data-copy-idx"));
    if (!ev || !ev.answers || !ev.answers[idx]) return;

    var value = ev.answers[idx].value;
    copyText(value).then(function (ok) {
      if (ok) {
        var original = btn.textContent;
        btn.textContent = "복사됨 ✓";
        btn.classList.add("is-done");
        setTimeout(function () {
          btn.textContent = original;
          btn.classList.remove("is-done");
        }, 1600);
        toast("정답을 복사했습니다: " + value.slice(0, 24));
      } else {
        toast("복사가 막혔습니다. 정답을 길게 눌러 직접 복사해 주세요.");
      }
    });
  });

  /* ---------- 탭 / 검색 ---------- */

  el.tabs.addEventListener("click", function (event) {
    var tab = event.target.closest ? event.target.closest(".tab") : null;
    if (!tab) return;

    state.category = tab.getAttribute("data-category") || "all";
    Array.prototype.forEach.call(el.tabs.querySelectorAll(".tab"), function (node) {
      var active = node === tab;
      node.classList.toggle("is-active", active);
      node.setAttribute("aria-pressed", active ? "true" : "false");
    });
    render();
  });

  el.search.addEventListener("input", function () {
    state.query = el.search.value || "";
    render();
  });

  /* ---------- 뉴스레터 ---------- */

  el.nlForm.addEventListener("submit", function (event) {
    event.preventDefault();
    var email = document.getElementById("email");
    var value = (email && email.value || "").trim();
    var looksLikeMail = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value);

    if (!looksLikeMail) {
      el.nlNote.textContent = "이메일 주소를 다시 확인해 주세요.";
      if (email) email.focus();
      return;
    }
    // TODO: 뉴스레터 서비스를 연결하면 form action 으로 실제 전송합니다. (README 참고)
    el.nlNote.textContent = "구독 폼이 아직 연결되지 않았습니다. " + value + " 로는 아직 발송되지 않습니다.";
    toast("뉴스레터 연결 전입니다. 운영자 안내를 기다려 주세요.");
  });

  /* ---------- 데이터 불러오기 ---------- */

  function showLoadError(message) {
    el.summary.innerHTML = "이벤트를 불러오지 못했습니다.";
    el.feed.innerHTML = "";
    el.empty.hidden = false;
    el.empty.textContent = message;
  }

  fetch(DATA_URL, { cache: "no-cache" })
    .then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    })
    .then(function (data) {
      state.events = Array.isArray(data.events) ? data.events : [];
      state.loaded = true;

      var todayStr = kstToday();
      var p = todayStr.split("-").map(Number);
      el.today.textContent = p[0] + "년 " + p[1] + "월 " + p[2] + "일 " +
        ["일", "월", "화", "수", "목", "금", "토"][new Date(Date.UTC(p[0], p[1] - 1, p[2])).getUTCDay()] + "요일";

      var stamp = data.site && data.site.updated_at ? formatStamp(data.site.updated_at) : "";
      el.updated.textContent = stamp ? "정답 업데이트 " + stamp : "매일 업데이트";

      render();
    })
    .catch(function (err) {
      showLoadError("data/events.json 을 읽지 못했습니다(" + err.message + "). 로컬에서 파일을 직접 열었다면 간단한 서버로 열어 주세요: python3 -m http.server");
    });
})();
