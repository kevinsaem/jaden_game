/* 도와줘요 케빈! — 학생 도움 요청 위젯 (게임웹 공용)
 *
 * 로그인 상태에서만 동작. 페이지에 `[data-help-kevin]` 요소가 있으면 그걸
 * 트리거(인라인 버튼)로 쓰고, 없으면 우측 하단에 떠있는 FAB를 스스로 만든다.
 * 백엔드: /api/help/request(status|생성|cancel) — 관리자 수업현황보드가 같은 DB를 읽음.
 *
 * 원칙
 *  - 순수 JS 자립형: Alpine/Tailwind에 의존하지 않는다(어느 페이지든 동작).
 *  - 요청 내용은 textContent로만 출력한다 (XSS 방지 — innerHTML 금지).
 *  - fetch는 same-origin. 서버가 Origin/Referer도 한 번 더 검증한다.
 */
(function () {
  'use strict';
  if (window.__helpKevinLoaded) return;
  window.__helpKevinLoaded = true;

  var API = {
    status: '/api/help/request/status',
    create: '/api/help/request',
    cancel: '/api/help/request/cancel',
  };
  var REASONS = ['에러가 나요', '다음 단계를 모르겠어요', '실행이 안 돼요', '질문이 있어요'];

  var state = { pending: false, content: '', time: '', busy: false };
  var el = {}; // DOM 참조 모음

  function injectStyles() {
    var css = [
      /* 떠있는 버튼(FAB) — 인라인 트리거가 없는 페이지의 폴백 */
      '.hk-fab{position:fixed;right:16px;bottom:calc(20px + env(safe-area-inset-bottom,0px));z-index:2147483000;',
      'display:flex;align-items:center;gap:8px;border:none;cursor:pointer;border-radius:999px;',
      'padding:12px 18px;font-family:Pretendard,-apple-system,sans-serif;font-weight:800;font-size:14px;',
      'color:#fff;background:#e0403a;box-shadow:0 8px 24px rgba(0,0,0,.45);transition:transform .12s ease;}',
      '.hk-fab:active{transform:scale(.95);}',
      '.hk-fab.hk-pending{background:#F4C430;color:#1a1200;animation:hk-pulse 1.4s ease-in-out infinite;}',
      '@keyframes hk-pulse{0%,100%{box-shadow:0 8px 24px rgba(244,196,48,.25);}50%{box-shadow:0 8px 34px rgba(244,196,48,.65);}}',
      '.hk-fab .hk-ico{font-size:18px;line-height:1;}',
      /* 인라인 버튼 — 로비 우측 카드 사이에 놓이는 형태 */
      '.hk-inline{display:flex;align-items:center;gap:12px;width:100%;box-sizing:border-box;cursor:pointer;',
      "font-family:Pretendard,-apple-system,'Apple SD Gothic Neo',sans-serif;text-align:left;color:#fff;",
      'border:1px solid rgba(224,64,58,.5);border-radius:14px;padding:14px 16px;',
      'background:linear-gradient(135deg,rgba(224,64,58,.20),rgba(224,64,58,.06));',
      'transition:transform .12s ease,box-shadow .2s ease,border-color .2s ease;box-shadow:0 0 0 rgba(0,0,0,0);}',
      '.hk-inline:hover{transform:translateY(-1px);border-color:rgba(224,64,58,.85);box-shadow:0 8px 22px rgba(224,64,58,.22);}',
      '.hk-inline:active{transform:translateY(0);}',
      '.hk-inline:focus-visible{outline:2px solid #3FD7C9;outline-offset:2px;}',
      '.hk-inline-ic{font-size:22px;line-height:1;flex:0 0 auto;filter:drop-shadow(0 2px 6px rgba(224,64,58,.5));}',
      '.hk-inline-txt{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px;}',
      '.hk-inline-t{font-weight:800;font-size:15px;line-height:1.2;}',
      '.hk-inline-s{font-size:12px;color:rgba(255,255,255,.62);line-height:1.2;}',
      '.hk-inline-arrow{flex:0 0 auto;font-size:20px;line-height:1;color:rgba(255,255,255,.5);font-weight:700;}',
      '.hk-inline.hk-inline-on{border-color:rgba(244,196,48,.6);',
      'background:linear-gradient(135deg,rgba(244,196,48,.22),rgba(244,196,48,.06));animation:hk-inline-pulse 1.6s ease-in-out infinite;}',
      '.hk-inline.hk-inline-on .hk-inline-ic{filter:drop-shadow(0 2px 6px rgba(244,196,48,.5));}',
      '@keyframes hk-inline-pulse{0%,100%{box-shadow:0 0 0 rgba(244,196,48,0);}50%{box-shadow:0 6px 22px rgba(244,196,48,.3);}}',
      /* 오버레이 + 시트 (팝업) */
      '.hk-overlay{position:fixed;inset:0;z-index:2147483001;background:rgba(4,7,13,.72);',
      'display:none;align-items:flex-end;justify-content:center;padding:0;}',
      '.hk-overlay.hk-open{display:flex;}',
      '@media(min-width:768px){.hk-overlay{align-items:center;padding:16px;}}',
      '.hk-sheet{width:100%;max-width:440px;background:#0d1119;color:#e8edf5;',
      'border:1px solid rgba(63,215,201,.18);border-radius:20px 20px 0 0;padding:20px 20px 28px;',
      "font-family:Pretendard,-apple-system,'Apple SD Gothic Neo',sans-serif;",
      'max-height:86vh;overflow-y:auto;box-shadow:0 -12px 40px rgba(0,0,0,.5);}',
      '@media(min-width:768px){.hk-sheet{border-radius:20px;}}',
      '.hk-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;}',
      '.hk-title{font-weight:800;font-size:18px;margin:0;}',
      '.hk-x{background:none;border:none;color:#8b97a8;font-size:22px;line-height:1;cursor:pointer;padding:4px;}',
      '.hk-desc{font-size:14px;color:#aeb9c8;margin:0 0 10px;}',
      '.hk-chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;}',
      '.hk-chip{border:1px solid rgba(255,255,255,.14);background:#141a24;color:#cdd6e2;border-radius:999px;',
      'padding:7px 13px;font-size:13px;font-weight:600;cursor:pointer;font-family:inherit;transition:all .12s;}',
      '.hk-chip.hk-on{background:#3FD7C9;color:#04241f;border-color:#3FD7C9;}',
      '.hk-ta{width:100%;box-sizing:border-box;background:#0a0e15;color:#e8edf5;',
      'border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:12px;font-size:14px;',
      'font-family:inherit;resize:none;outline:none;}',
      '.hk-ta:focus{border-color:#3FD7C9;}',
      '.hk-err{color:#ff8a80;font-size:12px;margin:6px 0 0;min-height:14px;}',
      '.hk-btn{width:100%;margin-top:12px;border:none;border-radius:12px;padding:14px;cursor:pointer;',
      'font-family:inherit;font-weight:800;font-size:15px;color:#fff;background:#e0403a;transition:transform .1s;}',
      '.hk-btn:active{transform:scale(.99);}',
      '.hk-btn:disabled{opacity:.4;cursor:default;}',
      '.hk-cancel{background:#1b222d;color:#cdd6e2;}',
      '.hk-wait{border:1px solid rgba(244,196,48,.35);background:rgba(244,196,48,.08);',
      'border-radius:14px;padding:16px;text-align:center;}',
      '.hk-wait-t{color:#F4C430;font-weight:800;font-size:14px;margin:0;}',
      '.hk-wait-s{color:#9aa6b5;font-size:12px;margin:4px 0 0;}',
      '.hk-wait-c{margin:10px 0 0;background:#0a0e15;border:1px solid rgba(255,255,255,.1);',
      'border-radius:10px;padding:9px 12px;font-size:14px;color:#e8edf5;word-break:break-word;}',
      '.hk-hide{display:none !important;}',
      '@media(prefers-reduced-motion:reduce){.hk-fab.hk-pending,.hk-inline.hk-inline-on{animation:none;}}',
    ].join('');
    var s = document.createElement('style');
    s.id = 'hk-styles';
    s.textContent = css;
    document.head.appendChild(s);
  }

  function buildModal() {
    var overlay = document.createElement('div');
    overlay.className = 'hk-overlay';
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) closeModal();
    });

    var sheet = document.createElement('div');
    sheet.className = 'hk-sheet';

    var head = document.createElement('div');
    head.className = 'hk-head';
    var title = document.createElement('h3');
    title.className = 'hk-title';
    title.textContent = '🆘 도와줘요 케빈!';
    var xBtn = document.createElement('button');
    xBtn.type = 'button';
    xBtn.className = 'hk-x';
    xBtn.setAttribute('aria-label', '닫기');
    xBtn.textContent = '×';
    xBtn.addEventListener('click', closeModal);
    head.appendChild(title);
    head.appendChild(xBtn);

    // 요청 폼 뷰
    var formView = document.createElement('div');
    var desc = document.createElement('p');
    desc.className = 'hk-desc';
    desc.textContent = '어떤 도움이 필요한가요?';
    var chips = document.createElement('div');
    chips.className = 'hk-chips';
    REASONS.forEach(function (r) {
      var c = document.createElement('button');
      c.type = 'button';
      c.className = 'hk-chip';
      c.textContent = r;
      c.addEventListener('click', function () {
        el.textarea.value = r;
        syncChips();
      });
      chips.appendChild(c);
    });
    var ta = document.createElement('textarea');
    ta.className = 'hk-ta';
    ta.rows = 3;
    ta.maxLength = 1000;
    ta.placeholder = '직접 적어도 돼요 (예: 3단계에서 에러가 나요)';
    ta.addEventListener('input', syncChips);
    var err = document.createElement('p');
    err.className = 'hk-err';
    var sendBtn = document.createElement('button');
    sendBtn.type = 'button';
    sendBtn.className = 'hk-btn';
    sendBtn.textContent = '멘토에게 도움 요청 보내기';
    sendBtn.addEventListener('click', submit);
    formView.appendChild(desc);
    formView.appendChild(chips);
    formView.appendChild(ta);
    formView.appendChild(err);
    formView.appendChild(sendBtn);

    // 대기 중 뷰
    var waitView = document.createElement('div');
    var wbox = document.createElement('div');
    wbox.className = 'hk-wait';
    var wt = document.createElement('p');
    wt.className = 'hk-wait-t';
    wt.textContent = '멘토 선생님이 곧 도와주러 갑니다!';
    var ws = document.createElement('p');
    ws.className = 'hk-wait-s';
    var wc = document.createElement('p');
    wc.className = 'hk-wait-c';
    wbox.appendChild(wt);
    wbox.appendChild(ws);
    wbox.appendChild(wc);
    var cancelBtn = document.createElement('button');
    cancelBtn.type = 'button';
    cancelBtn.className = 'hk-btn hk-cancel';
    cancelBtn.textContent = '요청 취소하기';
    cancelBtn.addEventListener('click', cancel);
    waitView.appendChild(wbox);
    waitView.appendChild(cancelBtn);

    sheet.appendChild(head);
    sheet.appendChild(formView);
    sheet.appendChild(waitView);
    overlay.appendChild(sheet);
    document.body.appendChild(overlay);

    el.overlay = overlay;
    el.chips = chips;
    el.textarea = ta;
    el.err = err;
    el.sendBtn = sendBtn;
    el.formView = formView;
    el.waitView = waitView;
    el.waitSub = ws;
    el.waitContent = wc;
    el.cancelBtn = cancelBtn;
  }

  function buildFab() {
    var fab = document.createElement('button');
    fab.type = 'button';
    fab.className = 'hk-fab';
    fab.setAttribute('aria-label', '도와줘요 케빈');
    var ico = document.createElement('span');
    ico.className = 'hk-ico';
    ico.textContent = '🆘';
    var lbl = document.createElement('span');
    lbl.textContent = '도와줘요!';
    fab.appendChild(ico);
    fab.appendChild(lbl);
    fab.addEventListener('click', openModal);
    document.body.appendChild(fab);
    el.fab = fab;
    el.fabLbl = lbl;
  }

  function wireInline(node) {
    // 페이지가 제공한 인라인 버튼을 트리거로 사용
    node.classList.add('hk-inline');
    if (!node.querySelector('.hk-inline-t')) {
      // 최소 구조가 없으면 만들어 넣는다
      node.textContent = '';
      var ic = document.createElement('span'); ic.className = 'hk-inline-ic'; ic.textContent = '🆘';
      var tx = document.createElement('span'); tx.className = 'hk-inline-txt';
      var t = document.createElement('span'); t.className = 'hk-inline-t';
      var s = document.createElement('span'); s.className = 'hk-inline-s';
      tx.appendChild(t); tx.appendChild(s);
      var ar = document.createElement('span'); ar.className = 'hk-inline-arrow'; ar.textContent = '›';
      node.appendChild(ic); node.appendChild(tx); node.appendChild(ar);
    }
    node.addEventListener('click', openModal);
    node.removeAttribute('hidden');
    el.inline = node;
    el.inlineT = node.querySelector('.hk-inline-t');
    el.inlineS = node.querySelector('.hk-inline-s');
  }

  function syncChips() {
    var v = (el.textarea.value || '').trim();
    Array.prototype.forEach.call(el.chips.children, function (c) {
      if (c.textContent === v) c.classList.add('hk-on');
      else c.classList.remove('hk-on');
    });
    el.sendBtn.disabled = state.busy || !v;
  }

  function render() {
    // 떠있는 버튼(있으면)
    if (el.fab) {
      if (state.pending) { el.fab.classList.add('hk-pending'); el.fabLbl.textContent = '도움 요청 중…'; }
      else { el.fab.classList.remove('hk-pending'); el.fabLbl.textContent = '도와줘요!'; }
    }
    // 인라인 버튼(있으면)
    if (el.inline) {
      if (state.pending) {
        el.inline.classList.add('hk-inline-on');
        el.inlineT.textContent = '도움 요청 중…';
        el.inlineS.textContent = '선생님이 곧 도와주러 와요 · 눌러서 확인';
      } else {
        el.inline.classList.remove('hk-inline-on');
        el.inlineT.textContent = '도와줘요 케빈!';
        el.inlineS.textContent = '막히면 선생님을 불러요';
      }
    }
    // 모달 내부 뷰 전환
    if (state.pending) {
      el.formView.classList.add('hk-hide');
      el.waitView.classList.remove('hk-hide');
      el.waitSub.textContent = (state.time ? state.time + ' 요청 · ' : '') + '순서대로 도와드려요';
      el.waitContent.textContent = state.content || '';
    } else {
      el.waitView.classList.add('hk-hide');
      el.formView.classList.remove('hk-hide');
      syncChips();
    }
    el.cancelBtn.disabled = state.busy;
    el.sendBtn.textContent = state.busy ? '보내는 중…' : '멘토에게 도움 요청 보내기';
  }

  function openModal() {
    el.overlay.classList.add('hk-open');
    el.err.textContent = '';
    refresh();
  }
  function closeModal() {
    el.overlay.classList.remove('hk-open');
  }

  function applyStatus(d) {
    state.pending = !!(d && d.pending);
    state.content = (d && d.content) || '';
    state.time = (d && d.time_hm) || '';
    render();
  }

  function refresh() {
    fetch(API.status, { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d) applyStatus(d); })
      .catch(function () { /* 무시 */ });
  }

  function submit() {
    var content = (el.textarea.value || '').trim();
    if (state.busy || !content) return;
    state.busy = true; el.err.textContent = ''; render();
    fetch(API.create, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: content }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok || !res.d || !res.d.ok) {
          el.err.textContent = (res.d && res.d.error) || '전송에 실패했어요. 다시 시도해주세요.';
          return;
        }
        el.textarea.value = '';
        applyStatus(res.d);
      })
      .catch(function () {
        el.err.textContent = '전송에 실패했어요. 다시 시도해주세요.';
      })
      .finally(function () { state.busy = false; render(); });
  }

  function cancel() {
    if (state.busy) return;
    state.busy = true; render();
    fetch(API.cancel, { method: 'POST', credentials: 'same-origin' })
      .then(function () { applyStatus({ pending: false }); })
      .catch(function () { /* 무시 */ })
      .finally(function () { state.busy = false; render(); });
  }

  function start() {
    // 로그인 상태에서만 — status 200이면 위젯 활성화, 401/403이면 아무것도 안 함
    fetch(API.status, { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return; // 미로그인
        injectStyles();
        buildModal();
        var inline = document.querySelector('[data-help-kevin]');
        if (inline) wireInline(inline);
        else buildFab();
        applyStatus(d);
      })
      .catch(function () { /* 무시 — 위젯 미표시 */ });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
