// ============================================================
// 공용 인터랙션 (프로토타입용 최소 로직)
// - 스크롤 시 헤더 하단 라인
// - 세그먼트 탭 전환 (data-panel <-> button:nth-child)
// - 토스트 · 바텀시트 헬퍼
// ============================================================

// 헤더 스크롤 라인
document.addEventListener('DOMContentLoaded', () => {
  const hdr = document.querySelector('.pm-header');
  if (hdr) {
    document.addEventListener('scroll', () => {
      hdr.classList.toggle('scrolled', window.scrollY > 4);
    }, { passive: true });
  }

  // 세그먼트 탭 자동 전환
  document.querySelectorAll('.pm-seg').forEach(seg => {
    const btns = [...seg.querySelectorAll('button')];
    // 콘텐츠 영역: .pm-seg-content 는 pm-seg 바로 다음 sibling 을 우선 탐색
    let scope = seg.closest('.pm-section') || seg.parentElement;
    let content = scope.querySelector('.pm-seg-content');
    if (!content) {
      // 다음 형제 섹션에서 찾기 — 섹션 자체가 .pm-seg-content 인 경우도 인식
      let next = seg.closest('.pm-section')?.nextElementSibling;
      while (next && !content) {
        if (next.matches?.('.pm-seg-content')) { content = next; break; }
        content = next.querySelector?.('.pm-seg-content');
        if (content) break;
        next = next.nextElementSibling;
      }
    }
    btns.forEach((btn, i) => {
      btn.addEventListener('click', () => {
        btns.forEach(b => b.setAttribute('aria-selected', 'false'));
        btn.setAttribute('aria-selected', 'true');
        if (content) {
          content.querySelectorAll('[data-panel]').forEach(p => p.classList.remove('active'));
          const panel = content.querySelector(`[data-panel="${i}"]`);
          panel?.classList.add('active');
        }
      });
    });
  });
});

// 토스트
window.pmToast = function (msg, dur = 1800) {
  let t = document.querySelector('.pm-toast');
  if (!t) {
    t = document.createElement('div');
    t.className = 'pm-toast';
    document.body.appendChild(t);
  }
  t.textContent = msg;
  requestAnimationFrame(() => t.classList.add('show'));
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.remove('show'), dur);
};

// 바텀시트
window.pmSheet = function ({ title, desc, actions = [] }) {
  const scrim = document.createElement('div');
  scrim.className = 'pm-sheet-scrim';
  const sheet = document.createElement('div');
  sheet.className = 'pm-sheet';
  sheet.innerHTML =
    '<div class="grabber"></div>' +
    `<h3 class="sheet-title">${title || ''}</h3>` +
    (desc ? `<p class="sheet-desc">${desc}</p>` : '') +
    '<div style="display:flex; flex-direction:column; gap: 8px; margin-top: 16px;"></div>';
  const actWrap = sheet.querySelector('div:last-child');
  actions.forEach((a) => {
    const b = document.createElement('button');
    b.className = 'pm-btn ' + (a.style || 'ghost') + ' block';
    b.textContent = a.label;
    b.addEventListener('click', () => {
      close();
      a.onClick?.();
    });
    actWrap.appendChild(b);
  });
  document.body.appendChild(scrim);
  document.body.appendChild(sheet);
  requestAnimationFrame(() => {
    scrim.classList.add('show');
    sheet.classList.add('show');
  });
  function close() {
    scrim.classList.remove('show');
    sheet.classList.remove('show');
    setTimeout(() => {
      scrim.remove();
      sheet.remove();
    }, 300);
  }
  scrim.addEventListener('click', close);
  return { close };
};
