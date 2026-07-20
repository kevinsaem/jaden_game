/* ============================================================
 * 모바일 1단계 공통 JS
 *  - 하단 탭바 자동 삽입 (현재 페이지 활성 표시)
 *  - 게임 페이지 진입 시 모바일이면 "PC 전용" 토스트
 * ============================================================ */
(function(){
  if (typeof window === 'undefined' || typeof document === 'undefined') return;

  // ── 0) viewport 보정 — 일부 페이지 누락 대비
  if (!document.querySelector('meta[name="viewport"]')) {
    const m = document.createElement('meta');
    m.name = 'viewport';
    m.content = 'width=device-width,initial-scale=1,viewport-fit=cover';
    document.head.appendChild(m);
  }

  // ── 1) 하단 탭바 ──────────────────────────────────────
  // 현재 경로 기준 활성 탭 판정
  function activeKey() {
    const p = location.pathname.toLowerCase();
    if (p === '/' || p.endsWith('/index.html')) return null;       // 로그인은 탭바 X
    if (p.endsWith('/lobby.html')) return 'lobby';
    if (p.endsWith('/plaza.html')) return 'plaza';
    if (p.endsWith('/lab.html')) return 'lab';
    if (p.startsWith('/wallet/') || p === '/market.html' || p === '/inventory.html') return 'wallet';
    return 'lobby';
  }

  // 시안 단색 SVG 라인 아이콘 — 1.6px stroke, currentColor
  const ICONS = {
    lobby: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/></svg>',
    plaza: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7h18v11H3z"/><path d="M3 11h18"/><path d="M8 18v3"/><path d="M16 18v3"/></svg>',
    lab:   '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3h6"/><path d="M10 3v6.5L4.6 19a1.5 1.5 0 0 0 1.3 2.2h12.2A1.5 1.5 0 0 0 19.4 19L14 9.5V3"/></svg>',
    wallet:'<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="6" width="18" height="14" rx="2"/><path d="M3 10h18"/><path d="M16 15h3"/></svg>',
  };

  function buildTabbar() {
    const key = activeKey();
    if (key === null) return null;
    const nav = document.createElement('nav');
    nav.className = 'm-tabbar';
    nav.setAttribute('aria-label', '모바일 메뉴');
    nav.innerHTML = `
      <a href="/lobby.html"          ${key==='lobby'  ? 'data-active' : ''}><span class="ic">${ICONS.lobby}</span><span>로비</span></a>
      <a href="/plaza.html"          ${key==='plaza'  ? 'data-active' : ''}><span class="ic">${ICONS.plaza}</span><span>광장</span></a>
      <a href="/lab.html"            ${key==='lab'    ? 'data-active' : ''}><span class="ic">${ICONS.lab}</span><span>연구실</span></a>
      <a href="/wallet/cash.html"    ${key==='wallet' ? 'data-active' : ''}><span class="ic">${ICONS.wallet}</span><span>지갑</span></a>
    `;
    return nav;
  }

  function mountTabbar() {
    if (document.querySelector('.m-tabbar')) return;
    const t = buildTabbar();
    if (t) document.body.appendChild(t);
  }

  // ── 2) PC 전용 게임 가드 ────────────────────────────
  function isMobile() {
    return window.matchMedia && window.matchMedia('(max-width:760px)').matches;
  }
  const GAME_PATHS = [
    '/mission-pick.html',
    '/mission-dogfight.html',
    '/future-stack.html',
    '/mission-report-dogfight.html',
  ];
  function isGameHref(href) {
    try {
      const u = new URL(href, location.origin);
      return GAME_PATHS.some(p => u.pathname.toLowerCase() === p);
    } catch (_) { return false; }
  }

  function showPcOnlyToast(title) {
    // 기존 토스트 있으면 제거
    document.querySelectorAll('.m-pc-toast').forEach(n => n.remove());
    const div = document.createElement('div');
    div.className = 'm-pc-toast';
    div.innerHTML = `
      <div class="ttl">PC에서 플레이</div>
      <div>${title || '이 게임은 PC에서 더 잘 동작해요.'}<br>모바일 전용 모드는 곧 추가됩니다.</div>
    `;
    document.body.appendChild(div);
    setTimeout(() => { div.style.transition = 'opacity .3s'; div.style.opacity = '0'; setTimeout(()=>div.remove(), 320); }, 2800);
  }

  function attachPcGuard() {
    if (!isMobile()) return;
    document.addEventListener('click', function(e){
      const a = e.target.closest('a[href]');
      if (!a) return;
      if (isGameHref(a.getAttribute('href'))) {
        e.preventDefault(); e.stopPropagation();
        showPcOnlyToast();
      }
    }, true);
  }

  // ── 3) DOM ready ──
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { mountTabbar(); attachPcGuard(); });
  } else {
    mountTabbar(); attachPcGuard();
  }

  // export for pages that need it
  window.__mPcOnly = showPcOnlyToast;
})();
