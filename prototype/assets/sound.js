/* ============================================================
   케빈샘 THE GAME — 사운드 시스템 (외부 음원 없음 · WebAudio 합성)
   - SFX: click / lock / hit / miss / reward / enter / tick
   - BGM: 잔잔한 앰비언트 패드 루프 (아주 낮은 볼륨)
   - 음소거·BGM 토글(좌하단), localStorage 영속, 자동재생 정책 준수
   - 모든 prototype 페이지에 <script defer src="assets/sound.js"> 한 줄로 적용
   ============================================================ */
(function(){
  'use strict';
  var AC=null, master=null, bgmGain=null, bgmNodes=[], started=false;
  var muted = localStorage.getItem('kg_mute')==='1';
  var bgmOn = localStorage.getItem('kg_bgm')!=='0';   // 기본 ON(낮음)

  function ctx(){
    if(!AC){
      AC=new (window.AudioContext||window.webkitAudioContext)();
      master=AC.createGain(); master.gain.value=muted?0:0.9; master.connect(AC.destination);
    }
    return AC;
  }
  function now(){ return ctx().currentTime; }

  // ---- SFX ----
  function tone(freq,t0,dur,type,vol,glideTo){
    var c=ctx(), o=c.createOscillator(), g=c.createGain();
    o.type=type||'sine'; o.frequency.setValueAtTime(freq,t0);
    if(glideTo) o.frequency.exponentialRampToValueAtTime(glideTo,t0+dur);
    g.gain.setValueAtTime(0.0001,t0);
    g.gain.exponentialRampToValueAtTime(vol||0.2,t0+0.012);
    g.gain.exponentialRampToValueAtTime(0.0001,t0+dur);
    o.connect(g); g.connect(master); o.start(t0); o.stop(t0+dur+0.02);
  }
  function noise(t0,dur,vol,freq){
    var c=ctx(), n=c.createBufferSource(), b=c.createBuffer(1,c.sampleRate*dur,c.sampleRate);
    var d=b.getChannelData(0); for(var i=0;i<d.length;i++) d[i]=(Math.random()*2-1);
    n.buffer=b; var f=c.createBiquadFilter(); f.type='bandpass'; f.frequency.value=freq||1800; f.Q.value=0.8;
    var g=c.createGain(); g.gain.setValueAtTime(vol||0.15,t0);
    g.gain.exponentialRampToValueAtTime(0.0001,t0+dur);
    n.connect(f); f.connect(g); g.connect(master); n.start(t0); n.stop(t0+dur+0.02);
  }
  var SFX={
    click:function(t){ tone(660,t,0.07,'triangle',0.10); },
    tick:function(t){ tone(520,t,0.05,'sine',0.07); },
    lock:function(t){ tone(440,t,0.10,'sawtooth',0.12,880); noise(t,0.06,0.08,2600);
                       tone(1320,t+0.08,0.12,'sine',0.10); },
    hit:function(t){ noise(t,0.09,0.16,2200); tone(900,t,0.10,'square',0.12,260); },
    miss:function(t){ tone(180,t,0.12,'sawtooth',0.08,120); },
    reward:function(t){ [0,0.09,0.18].forEach(function(d,i){ tone([523,659,784,1047][i],t+d,0.16,'triangle',0.13); }); },
    enter:function(t){ tone(220,t,0.5,'sine',0.12,660); noise(t,0.3,0.05,1200); },
  };
  function sfx(name){
    if(muted) return;
    try{ var c=ctx(); if(c.state==='suspended') c.resume(); (SFX[name]||SFX.click)(c.currentTime); }catch(e){}
  }

  // ---- BGM: 잔잔한 앰비언트 패드 ----
  function startBGM(){
    if(!bgmOn||muted) return;
    var c=ctx(); stopBGM();
    bgmGain=c.createGain(); bgmGain.gain.value=0; bgmGain.connect(master);
    var lp=c.createBiquadFilter(); lp.type='lowpass'; lp.frequency.value=900; lp.Q.value=0.6;
    lp.connect(bgmGain);
    // 부드러운 화음(낮은 보라/청록 무드) + 느린 필터 LFO
    [146.83,220.00,293.66,369.99].forEach(function(f,i){
      var o=c.createOscillator(); o.type=i%2?'triangle':'sine'; o.frequency.value=f;
      var g=c.createGain(); g.gain.value=0.05; o.connect(g); g.connect(lp); o.start(); bgmNodes.push(o,g);
    });
    var lfo=c.createOscillator(); lfo.frequency.value=0.06;
    var lg=c.createGain(); lg.gain.value=260; lfo.connect(lg); lg.connect(lp.frequency);
    lfo.start(); bgmNodes.push(lfo,lg);
    bgmGain.gain.linearRampToValueAtTime(0.045, c.currentTime+3); // 아주 낮게 페이드인
  }
  function stopBGM(){
    try{ bgmNodes.forEach(function(n){ try{n.stop&&n.stop();}catch(e){} try{n.disconnect();}catch(e){} }); }catch(e){}
    bgmNodes=[]; if(bgmGain){ try{bgmGain.disconnect();}catch(e){} bgmGain=null; }
  }

  // ---- 첫 사용자 제스처에 오디오 활성화 ----
  function kick(){
    if(started) return; started=true;
    try{ var c=ctx(); if(c.state==='suspended') c.resume(); if(bgmOn&&!muted) startBGM(); }catch(e){}
  }
  ['pointerdown','keydown','touchstart'].forEach(function(ev){
    window.addEventListener(ev, kick, {once:false, passive:true});
  });

  // ---- 버튼/카드 클릭 자동 클릭음 (디바운스) ----
  var lastClick=0;
  document.addEventListener('pointerdown', function(e){
    var el=e.target.closest && e.target.closest('button,.mcard,.seat,a.btn-edge,a.btn-mega,.gnb-tab,nav a,.cmpbar a');
    if(!el) return; var t=Date.now(); if(t-lastClick<60) return; lastClick=t; sfx('click');
  }, true);

  // ---- 좌하단 컨트롤 주입 ----
  function ic(p){ return '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>'; }
  var I_ON=ic('<path d="M4 9v6h4l5 4V5L8 9H4Z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 7a8 8 0 0 1 0 10"/>');
  var I_OFF=ic('<path d="M4 9v6h4l5 4V5L8 9H4Z"/><path d="M22 9l-6 6M16 9l6 6"/>');
  var I_NOTE=ic('<path d="M9 18V6l10-2v12"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="16" r="2"/>');
  function build(){
    if(document.getElementById('kg-sound')) return;
    var box=document.createElement('div'); box.id='kg-sound';
    box.style.cssText='position:fixed;left:14px;bottom:14px;z-index:90;display:flex;gap:8px;'+
      'background:rgba(10,11,24,.78);backdrop-filter:blur(6px);border:1px solid #2c3060;'+
      'border-radius:10px;padding:7px 9px';
    var b1=document.createElement('button'), b2=document.createElement('button');
    var st='width:30px;height:30px;display:grid;place-items:center;color:#A8AFDE;'+
      'background:transparent;border:0;cursor:pointer;border-radius:7px';
    b1.style.cssText=st; b2.style.cssText=st;
    b1.title='효과음 켜기/끄기'; b2.title='배경음악 켜기/끄기';
    function paint(){
      b1.innerHTML=muted?I_OFF:I_ON; b1.style.color=muted?'#6E72A0':'#7C7DE8';
      b2.innerHTML=I_NOTE; b2.style.color=(bgmOn&&!muted)?'#3FD7C9':'#6E72A0';
    }
    b1.onclick=function(){ muted=!muted; localStorage.setItem('kg_mute',muted?'1':'0');
      if(master) master.gain.value=muted?0:0.9;
      if(muted) stopBGM(); else if(bgmOn) startBGM(); paint(); if(!muted) sfx('tick'); };
    b2.onclick=function(){ bgmOn=!bgmOn; localStorage.setItem('kg_bgm',bgmOn?'1':'0');
      if(bgmOn&&!muted) startBGM(); else stopBGM(); paint(); };
    box.appendChild(b1); box.appendChild(b2); paint();
    document.body.appendChild(box);
  }
  if(document.readyState!=='loading') build();
  else document.addEventListener('DOMContentLoaded', build);

  // ---- 외부 공개 API ----
  window.kgSfx = sfx;
  window.kgSound = { sfx:sfx, startBGM:startBGM, stopBGM:stopBGM,
    mute:function(m){ muted=m; localStorage.setItem('kg_mute',m?'1':'0'); if(master)master.gain.value=m?0:0.9; } };
})();
