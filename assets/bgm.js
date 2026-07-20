/**
 * KG BGM — 공용 배경음악 컨트롤러
 * - 좌측 하단 fixed 🎵 아이콘 자동 주입
 * - 디폴트 ON (localStorage 'kg_bgm' 없으면 'on')
 * - 브라우저 autoplay 차단 시 첫 사용자 입력에서 자동 시작
 * - 페이지 간 이동 시 localStorage로 상태 유지
 * - lobby.html / mission.html 어디서나 동일 동작
 *
 * 음원: "Mechanolith" by Kevin MacLeod
 * 라이선스: Creative Commons Attribution 4.0 (https://creativecommons.org/licenses/by/4.0/)
 * 출처: https://incompetech.com  /  archive.org Kevin Macleod Action Cuts (2014)
 */
(function () {
  if (window.__KG_BGM__) return;
  window.__KG_BGM__ = true;

  // 페이지별 BGM 지정 가능 — HTML에서 <script>window.KG_BGM_SRC='...'</script> 두면 우선
  const SRC = window.KG_BGM_SRC || 'assets/audio/bgm.mp3';
  const KEY = 'kg_bgm';
  const VOL = (typeof window.KG_BGM_VOL === 'number') ? window.KG_BGM_VOL : 0.45;
  const LABEL = window.KG_BGM_LABEL || 'Mechanolith — Kevin MacLeod';

  // ── 스타일 주입
  const style = document.createElement('style');
  style.textContent = `
    .kg-bgm-btn{
      position:fixed; left:18px; bottom:18px; z-index:120;
      width:44px; height:44px; display:grid; place-items:center;
      background:rgba(7,10,16,.85); color:#3FD7C9;
      border:1px solid rgba(63,215,201,.45); border-radius:50%;
      cursor:pointer; box-shadow:0 8px 20px rgba(0,0,0,.5), 0 0 0 1px rgba(63,215,201,.08);
      font-family:'JetBrains Mono', monospace; font-size:18px; line-height:1;
      transition:color .15s, border-color .15s, background .15s, transform .15s;
      backdrop-filter:blur(6px);
    }
    .kg-bgm-btn:hover{ transform:translateY(-2px); border-color:#3FD7C9; }
    .kg-bgm-btn.off{ color:rgba(220,224,235,.55); border-color:rgba(255,255,255,.15); }
    .kg-bgm-btn.off::after{
      content:""; position:absolute; left:9px; right:9px; top:50%;
      height:2px; background:rgba(220,224,235,.6); transform:rotate(-30deg);
      border-radius:2px;
    }
    .kg-bgm-btn.pulse{ animation:kgBgmPulse 1.4s ease-in-out infinite; }
    @keyframes kgBgmPulse{
      0%,100%{ box-shadow:0 8px 20px rgba(0,0,0,.5), 0 0 0 0 rgba(63,215,201,.5); }
      50%    { box-shadow:0 8px 20px rgba(0,0,0,.5), 0 0 0 10px rgba(63,215,201,0); }
    }
    @media (max-width:640px){ .kg-bgm-btn{ left:12px; bottom:12px; width:40px; height:40px; font-size:16px; } }
  `;
  document.head.appendChild(style);

  // ── audio + 버튼 생성
  const audio = new Audio(SRC);
  audio.loop = true;
  audio.volume = VOL;
  audio.preload = 'auto';

  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'kg-bgm-btn';
  btn.setAttribute('aria-label', '배경음악');
  btn.textContent = '♪';

  function getState() {
    const v = localStorage.getItem(KEY);
    return v === 'off' ? 'off' : 'on'; // 디폴트 on
  }
  function setState(s) {
    localStorage.setItem(KEY, s);
    render();
  }
  function render() {
    const on = getState() === 'on';
    btn.classList.toggle('off', !on);
    btn.title = (on ? 'BGM ON · 클릭해서 끄기' : 'BGM OFF · 클릭해서 켜기')
              + '\n♪ ' + LABEL + ' (CC-BY 4.0)';
    if (on) {
      audio.play().then(() => {
        btn.classList.remove('pulse');
      }).catch(() => {
        // autoplay 차단됨 → 첫 입력 대기
        btn.classList.add('pulse');
        armAutoStart();
      });
    } else {
      audio.pause();
      btn.classList.remove('pulse');
    }
  }

  let autoArmed = false;
  function armAutoStart() {
    if (autoArmed) return;
    autoArmed = true;
    const onFirstInput = () => {
      if (getState() === 'on') {
        audio.play().then(() => btn.classList.remove('pulse')).catch(() => {});
      }
      window.removeEventListener('pointerdown', onFirstInput, true);
      window.removeEventListener('keydown', onFirstInput, true);
    };
    window.addEventListener('pointerdown', onFirstInput, true);
    window.addEventListener('keydown', onFirstInput, true);
  }

  btn.addEventListener('click', (e) => {
    e.stopPropagation();
    setState(getState() === 'on' ? 'off' : 'on');
  });

  function attach() {
    if (!document.body.contains(btn)) document.body.appendChild(btn);
    render();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', attach, { once: true });
  } else {
    attach();
  }
})();
