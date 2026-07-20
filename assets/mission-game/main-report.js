// 오늘의 리포트 — 한 화면 통합 작성 (사장님 RX v4)
// 변경 (2026-06-25 v4):
//   - 단어 카테고리 3 분류 → 1 통합 (느낌/상황/키워드 구분 없음)
//   - 단어 추가 입력은 화면 최상단 단어 모음 박스 1곳만
//   - 각 미션 카드에는 같은 단어 풀에서 미션별 독립 선택 + 본문 + AI
//   - 일괄 저장 1버튼

(function () {
  'use strict';

  const AI_MIN_WORDS = 3;
  const AI_DAILY_LIMIT_PER_MISSION = 3;
  // 단일 분류로 통합 — 백엔드 호환 위해 kind='keyword' 사용
  const WORD_KIND = 'keyword';

  // ⚠️ [미사용] 아래 SEED_WORDS/KEYWORDS_BY_CAT/TOPIC_POOLS 등 추천단어 데이터는
  //    2026-07-13부터 사용하지 않는다. 추천단어는 백엔드 app/core/report_words.py 가
  //    단일 소스이며 buildMissionSuggestions()는 백엔드 결과(state.suggestCache)만 쓴다.
  //    단어를 바꾸려면 여기가 아니라 report_words.py 를 수정할 것. (SEED_CAT_LABELS만 사용 중)
  // === 학년별 감정·활동 시드 (2026-07-06 긍정 감정으로 통일) ===
  // 3 갈래 × 각 15개. 감정은 회고에서 학생에게 긍정적 자기평가를 유도하는 어휘만.
  const SEED_WORDS = {
    // 초1~초6 — 아이 눈높이 어휘, 감각적 표현
    elem: {
      emotion: [
        '재미', '신남', '뿌듯함', '설렘', '자신감', '즐거움', '기쁨', '행복',
        '후련함', '벅참', '궁금함', '기대감', '편안함', '상쾌함', '감동',
      ],
      activity: [
        '집중', '몰입', '반복', '도전', '질문', '협력', '도움받기', '알려주기',
        '실수', '다시하기', '끝까지', '발견', '정리', '기록', '연습',
      ],
    },
    // 중1~고3·성인 — 좀 더 개념적·성찰적 어휘
    mid: {
      emotion: [
        '성취감', '자신감', '몰입', '호기심', '만족', '뿌듯함', '설렘', '안도',
        '확신', '열정', '여유', '감사', '평온', '기대감', '자부심',
      ],
      activity: [
        '집중', '분석', '질문', '가설', '도전', '반복', '검증', '실수',
        '개선', '응용', '정리', '요약', '기록', '피드백', '성찰',
      ],
    },
  };
  const SEED_CAT_LABELS = { keyword: '미션 키워드', emotion: '감정', activity: '활동·태도' };
  function seedsForGrade(grade) {
    const g = (grade || '').trim();
    return g.startsWith('초') ? SEED_WORDS.elem : SEED_WORDS.mid;
  }

  // === 미션 카테고리별 확장 사전 (기본 fallback) ===
  // 20개 안팎으로 늘려 세밀한 재조합 가능. 토픽 매칭이 안 될 때 사용.
  const KEYWORDS_BY_CAT = {
    'c-code': [
      '코딩', '실행', '오류', '결과', '수정', '완성', '아이디어', '순서', '규칙',
      '변수', '조건', '반복', '함수', '입력', '출력', '저장', '테스트', '기능',
      '화면', '동작',
    ],
    'c-build': [
      '아이디어', '설계', '조립', '재료', '도구', '완성', '수정', '시연', '발표',
      '실패', '보완', '측정', '자르기', '붙이기', '고정', '균형', '구조', '모양',
      '색칠', '전시',
    ],
    'c-creat': [
      '상상', '스케치', '색감', '구도', '표현', '주제', '분위기', '연출', '제목',
      '완성', '수정', '캐릭터', '배경', '스토리', '리듬', '실험', '따라그리기',
      '창작', '아이디어', '전시',
    ],
    'c-train': [
      '반복', '속도', '정확도', '집중', '연습량', '단계', '오답', '복습', '점수',
      '루틴', '기록', '기억', '실수', '재도전', '체크', '목표', '기준', '평균',
      '분석', '기록장',
    ],
    'c-mentor': [
      '질문', '피드백', '조언', '예시', '시범', '확인', '교정', '격려', '목표',
      '개선', '이해', '설명', '다시듣기', '이해도', '메모', '체크', '요약',
      '연습', '숙제', '점검',
    ],
    'c-team': [
      '역할분담', '의견', '협력', '회의', '담당', '진행', '도움', '약속', '결과물',
      '아이디어', '토론', '조율', '양보', '리더', '기록', '발표', '시연', '피드백',
      '팀워크', '시간관리',
    ],
    'c-textbook': [
      '예제', '개념', '실습', '문제', '풀이', '해설', '단원', '연습문제', '복습',
      '응용', '요약', '정의', '공식', '보기', '오답', '정답', '이해', '숙제',
      '노트', '표시',
    ],
    'c-plaza': [
      '감상', '아이디어', '벤치마킹', '응원', '댓글', '좋아요', '발견', '영감',
      '도전', '공유', '관찰', '따라하기', '차이', '비교', '메모', '인상',
      '취향', '스타일', '표현', '후기',
    ],
  };

  // === 토픽별 도메인 어휘 사전 (2026-07-05) ===
  // 미션 이름에 아래 match 키워드가 있으면 그 토픽의 words를 우선 배치.
  // 케빈샘AI코딩학원 실제 커리큘럼 기반 (로블록스·스크래치·파이썬·클로드·게임·웹·아두이노·그리기·독서·수학·발표·실험·로봇·음악·영어).
  const TOPIC_POOLS = [
    { key: 'roblox', match: ['로블록스', 'roblox', '로블럭스'], words: [
      '아바타', '월드', '스튜디오', '스크립트', '파트', '점프', '뛰기', '앉기',
      '아이템', '코인', '점수', '스테이지', 'NPC', '적', '함정', '발판', '리스폰',
      '스폰지점', '애니메이션', '효과음', '카메라', '이벤트', '팀', '시연', '테스트플레이',
      '아이디어', '완성', '수정', '오류', '리더보드',
    ]},
    { key: 'scratch', match: ['스크래치', 'scratch'], words: [
      '스프라이트', '배경', '무대', '블록', '초록깃발', '반복하기', '만약',
      '방향', '회전', '좌표', '소리', '신호', '대사', '크기', '모양',
      '무한반복', '기다리기', '마우스', '키보드', '점수', '변수', '리스트',
      '캐릭터', '이벤트', '충돌', '시작', '끝', '아이디어', '수정', '완성',
    ]},
    { key: 'python', match: ['파이썬', 'python', '텍스트코딩'], words: [
      '변수', '함수', '리스트', '반복문', '조건문', '문자열', '숫자', '입력',
      '출력', 'print', 'input', '오류', '실행', '결과', '주석', '들여쓰기',
      '계산', '저장', '알고리즘', '순서도', '테스트', '수정', '완성',
      '아이디어', '실습', '문제', '풀이',
    ]},
    { key: 'claude_ai', match: ['클로드', 'claude', 'ai', '챗지피티', 'chatgpt', '인공지능'], words: [
      'AI', '프롬프트', '질문', '답변', '대화', '명령어', '지시', '요청',
      '다시요청', '오답', '수정', '아이디어', '결과확인', '길이조절', '예시',
      '도구활용', '학습', '조사', '요약', '번역', '검토', '비교', '창작',
      '아이디어정리',
    ]},
    { key: 'game_making', match: ['게임만들기', '게임제작', '게임개발', '게임'], words: [
      '캐릭터', '배경', '점수', '목숨', '스테이지', '아이템', '적', '함정',
      '벽', '문', '열쇠', '목표', '규칙', '사운드', '효과음', '스타트', '엔딩',
      '시연', '플레이', '테스트', '난이도', '보스', '스킬', '체력',
      '아이디어', '수정', '완성',
    ]},
    { key: 'web', match: ['웹', 'html', 'css', '웹사이트', '홈페이지'], words: [
      '태그', '스타일', '색상', '배경색', '글자', '이미지', '링크', '버튼',
      '레이아웃', '정렬', '여백', '테두리', '크기', '반응형', '메뉴',
      '헤더', '푸터', '이모지', '아이콘', '폰트', '디자인', '완성', '수정',
      '테스트', '공유',
    ]},
    { key: 'arduino', match: ['아두이노', 'arduino', '피지컬', '회로', '전자'], words: [
      '센서', 'LED', '모터', '회로', '브레드보드', '배터리', '스위치', '부저',
      '저항', '점퍼선', '업로드', '시리얼모니터', '온도', '밝기', '소리',
      '연결', '테스트', '고장', '수정', '완성', '작동', '측정', '실험',
    ]},
    { key: 'draw_art', match: ['그리기', '그림', '드로잉', '일러스트', '만화', '캐릭터', '디자인'], words: [
      '색깔', '선', '도형', '배경', '인물', '표정', '명암', '채색', '스케치',
      '밑그림', '완성', '구도', '원근', '명도', '채도', '캐릭터', '옷', '머리',
      '눈', '입', '자세', '동작', '아이디어', '수정',
    ]},
    { key: 'reading_writing', match: ['독서', '책', '동화', '소설', '글쓰기', '일기', '작문', '독후감', '시'], words: [
      '제목', '주제', '인물', '사건', '배경', '시작', '전개', '결말', '느낀점',
      '표현', '문장', '단락', '낱말', '뜻', '요약', '주인공', '갈등', '해결',
      '감동', '재미있는장면', '기억나는말', '교훈', '질문', '상상',
    ]},
    { key: 'math_drill', match: ['수학', '구구단', '연산', '계산', '분수', '방정식', '도형'], words: [
      '공식', '계산', '문제', '정답', '오답', '속도', '정확도', '반복', '실수',
      '시간', '풀이', '검산', '응용', '개념', '개수', '분모', '분자', '더하기',
      '빼기', '곱하기', '나누기', '단위', '규칙', '기록',
    ]},
    { key: 'presentation', match: ['발표', '프레젠테이션', '스피치', 'ppt'], words: [
      '준비', '대본', '목소리', '눈맞춤', '자세', '질문', '답변', '예시',
      '근거', '청중', '슬라이드', '침착', '떨림', '연습', '마무리', '자신감',
      '아이컨택', '몸짓', '억양', '시간관리', '요약',
    ]},
    { key: 'science_exp', match: ['실험', '과학', '탐구', '관찰'], words: [
      '가설', '관찰', '결과', '도구', '안전', '기록', '비교', '변화', '원리',
      '재료', '예상', '확인', '다시해보기', '측정', '수치', '색', '온도',
      '반응', '오차', '주의', '스케치',
    ]},
    { key: 'robot', match: ['로봇', 'ev3', 'spike', '레고', '조립', '기계'], words: [
      '조립', '부품', '나사', '프레임', '바퀴', '모터', '센서', '프로그램',
      '명령', '회전', '이동', '정지', '코스', '미로', '균형', '속도', '방향',
      '아이디어', '수정', '완성', '시연', '오작동',
    ]},
    { key: 'music', match: ['음악', '피아노', '노래', '악기', '리듬', '드럼', '기타'], words: [
      '멜로디', '리듬', '박자', '음', '코드', '손가락', '연습', '반복',
      '실수', '완주', '감정', '강약', '빠르기', '음정', '박수', '가사',
      '악보', '연주', '녹음', '집중',
    ]},
    { key: 'english', match: ['영어', 'english', '단어', '문법', '회화'], words: [
      '단어', '발음', '스펠링', '문장', '문법', '읽기', '쓰기', '듣기',
      '말하기', '뜻', '해석', '외우기', '반복', '연습', '문제', '오답',
      '예문', '대화', '표현', '자신감',
    ]},
  ];
  const TOPIC_MATCH_RX = TOPIC_POOLS.map(t => ({
    key: t.key,
    rx: new RegExp('(' + t.match.map(k => k.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&')).join('|') + ')', 'i'),
    words: t.words,
  }));

  // 미션 이름 → 의미 있는 토큰 (2~8자, 공백/기호 기준 분리)
  function extractNameTokens(name) {
    if (!name) return [];
    const tokens = String(name)
      .replace(/[\[\](){}·.,!?/\\\-–—:;]/g, ' ')
      .split(/\s+/)
      .filter((t) => t.length >= 2 && t.length <= 8);
    // 중복 제거, 앞에서 4개
    const seen = new Set(); const out = [];
    for (const t of tokens) { if (!seen.has(t)) { seen.add(t); out.push(t); } if (out.length >= 4) break; }
    return out;
  }

  // 결정적 해시 (문자열 → uint32) — 같은 ref는 항상 같은 seed
  function hashRef(s) {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < String(s).length; i++) {
      h ^= String(s).charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h >>> 0;
  }
  // mulberry32 PRNG — seed 하나로 재현 가능한 난수열
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  // 배열을 seed 기반으로 결정적 셔플 (Fisher-Yates)
  function seededShuffle(arr, seed) {
    const out = arr.slice();
    const rnd = mulberry32(seed);
    for (let i = out.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
  }

  // 미션 이름에서 매칭되는 토픽 pool 반환 (여러 개 매칭 가능, 순서 유지)
  function matchTopicPools(name) {
    if (!name) return [];
    const nm = String(name);
    const hits = [];
    for (const t of TOPIC_MATCH_RX) {
      if (t.rx.test(nm)) hits.push(t);
    }
    return hits;
  }

  // 미션 한 개에 대한 추천 단어 3갈래 조합 반환 (2026-07-05 확장)
  // - keyword (12개): 이름 토큰 + 토픽 pool(매칭 시) + 카테고리 pool, 모두 미션 ref 시드로 셔플
  //   → 같은 카테고리·같은 토픽이라도 서로 다른 조합이 뜬다
  // - emotion / activity (각 12개): 학년 시드, 미션 ref 시드로 셔플 (미션마다 노출 순서 다름)
  // ★ 추천단어는 이제 백엔드(/api/game/report/suggest-words)가 '단일 소스'다.
  //   계산 로직·단어 데이터는 app/core/report_words.py 한 곳에서만 관리한다(여기 수정 X).
  //   boot()에서 state.suggestCache 에 미리 받아두고, 여기선 조회만 한다.
  //   → 백엔드 한 곳만 고치면 PC·모바일에 동시 반영된다.
  //   (위쪽 SEED_WORDS/KEYWORDS_BY_CAT/TOPIC_POOLS 등은 더 이상 사용하지 않는 잔재다.)
  function buildMissionSuggestions(m) {
    return state.suggestCache[m && m.ref] || { keyword: [], emotion: [], activity: [] };
  }

  // === DOM 헬퍼 ===
  const $ = (id) => document.getElementById(id);
  const root = $('root');
  const toastEl = $('toast');
  function toast(msg, ms = 1700) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('on');
    setTimeout(() => toastEl.classList.remove('on'), ms);
  }
  function el(tag, opts = {}, children = []) {
    const e = document.createElement(tag);
    if (opts.cls) e.className = opts.cls;
    if (opts.html) e.innerHTML = opts.html;
    if (opts.text) e.textContent = opts.text;
    if (opts.on) for (const k in opts.on) e.addEventListener(k, opts.on[k]);
    if (opts.attrs) for (const k in opts.attrs) e.setAttribute(k, opts.attrs[k]);
    for (const c of (children || [])) if (c) e.appendChild(c);
    return e;
  }
  async function api(path, opts = {}) {
    const r = await fetch(path, {
      method: opts.method || 'GET',
      credentials: 'same-origin',
      headers: opts.body ? { 'Content-Type': 'application/json' } : undefined,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    if (!r.ok) {
      const e = new Error('http'); e.status = r.status;
      try { e.data = await r.json(); } catch (_) {}
      throw e;
    }
    // 204 No Content 등 body 없는 응답 처리 (DELETE 등)
    if (r.status === 204 || r.headers.get('content-length') === '0') return null;
    const ct = r.headers.get('content-type') || '';
    if (!ct.includes('application/json')) return null;
    return r.json();
  }
  function cssId(s) { return String(s).replace(/[^a-zA-Z0-9_-]/g, '_'); }

  // 회차 ID (URL ?session=N) — boot()에서 채움
  let SESSION_ID = null;
  function readSessionFromUrl() {
    try {
      const qs = new URLSearchParams(location.search);
      const v = qs.get('session');
      return (v && /^\d+$/.test(v)) ? parseInt(v, 10) : null;
    } catch (_) { return null; }
  }

  // === 상태 ===
  const state = {
    missions: [],
    // 미션별 작성 상태: { ref: { selected:Set(words), aiDraft, body, aiRegenLeft } }
    perMission: {},
    // 학생 단어 풀 — 통합 1 리스트. 각 원소 { id, word }
    wordPool: [],
    existingByRef: {},
    // 학년 (추천 단어 세트 결정용) — boot()에서 채움
    grade: '',
    // 추천단어 캐시 — 백엔드(/report/suggest-words)가 단일 소스. { ref: {keyword,emotion,activity} }
    suggestCache: {},
  };

  function getMS(ref) {
    if (!state.perMission[ref]) {
      state.perMission[ref] = {
        selected: new Set(),
        aiDraft: null,
        body: '',
        images: [],   // 첨부 이미지 URL (미션당 최대 3장)
        aiRegenLeft: AI_DAILY_LIMIT_PER_MISSION,
      };
    }
    return state.perMission[ref];
  }

  // === 렌더 ===
  function render() {
    root.innerHTML = '';

    if (!state.missions.length) {
      root.appendChild(el('div', { cls: 'empty', text: '오늘 등록한 미션이 없어요. 먼저 미션 만들기를 해주세요.' }));
      return;
    }

    // 안내문
    const intro = el('div', { cls: 'rp-intro' }, [
      el('p', { html: `오늘 등록한 <b>${state.missions.length}개 미션</b> 회고를 한 화면에서 작성하세요.<br>먼저 아래 <b>내 단어</b>를 자유롭게 추가하고, 각 미션마다 그중에서 골라 본문을 적습니다.` }),
    ]);
    root.appendChild(intro);

    // ── 1. 학생 단어 풀 (1곳에서 추가) — 미션 카드마다 미션별 추천 스트립 별도 ──
    root.appendChild(renderWordPool());

    // ── 2. 미션 카드들 (세로 나열) — 각 미션마다 추천 스트립 + 풀에서 선택 ──
    for (let i = 0; i < state.missions.length; i++) {
      root.appendChild(renderMissionCard(state.missions[i], i));
    }

    // ── 3. 하단 일괄 저장 바 ──
    const saveBar = el('div', { cls: 'rp-save-bar' });
    saveBar.appendChild(el('span', { cls: 'cnt', attrs: { id: 'save-summary' } }));
    saveBar.appendChild(el('button', {
      cls: 'btn primary',
      text: '✓ 모두 저장하고 로비로 →',
      attrs: { type: 'button', id: 'save-all-btn' },
      on: { click: () => saveAll() },
    }));
    root.appendChild(saveBar);

    updateSaveSummary();
  }

  // 미션별 추천 단어 스트립 — 이 미션 문맥(이름·카테고리) + 학년 감정/활동.
  // 칩 클릭 → 풀에 추가 + 이 미션에 자동 선택. 이미 담긴 단어는 숨김.
  function renderMissionSuggestStrip(m) {
    const box = el('div', {
      cls: 'rp-suggest rp-suggest-mission',
      attrs: { 'data-suggest-ref': m.ref },
    });
    box.appendChild(el('div', { cls: 'h' }, [
      el('span', { cls: 't', text: '이 미션 추천 단어' }),
      el('span', { cls: 'sub', text: '눌러서 이 미션에 바로 담기' }),
    ]));
    const groups = buildMissionSuggestions(m);
    const usedWords = new Set(state.wordPool.map(sw => sw.word));
    const cats = ['keyword', 'emotion', 'activity'];
    let totalRemaining = 0;
    for (const cat of cats) {
      const words = (groups[cat] || []).filter(w => !usedWords.has(w));
      if (words.length === 0) continue;
      totalRemaining += words.length;
      const row = el('div', { cls: `rp-suggest-row rp-suggest-${cat}` });
      row.appendChild(el('span', { cls: 'rp-suggest-lab', text: SEED_CAT_LABELS[cat] }));
      const chips = el('div', { cls: 'rp-suggest-chips' });
      for (const w of words) {
        const chip = el('button', {
          cls: `rp-suggest-chip cat-${cat}`,
          text: w,
          attrs: { type: 'button', 'data-word': w },
        });
        chip.addEventListener('click', () => addSuggestedToMission(m.ref, w));
        chips.appendChild(chip);
      }
      row.appendChild(chips);
      box.appendChild(row);
    }
    if (totalRemaining === 0) {
      box.appendChild(el('div', { cls: 'rp-suggest-empty', text: '추천 단어를 모두 담았어요.' }));
    }
    return box;
  }

  // 추천 칩 → 풀 추가 + 이 미션에 자동 선택 (한 번의 클릭으로 완료)
  async function addSuggestedToMission(ref, word) {
    const inPool = state.wordPool.some(sw => sw.word === word);
    if (!inPool) {
      const added = await addPoolWordByString(word);
      if (!added) return;
    }
    const ms = getMS(ref);
    if (!ms.selected.has(word)) {
      ms.selected.add(word);
      refreshMissionGrid(ref);
      // 3개 이상 선택되면 AI 보조 버튼 활성화 (toggleSelect와 동일 로직)
      const aiBtn = $(`ai-btn-${cssId(ref)}`);
      if (aiBtn) aiBtn.disabled = ms.selected.size < AI_MIN_WORDS;
      updateSaveSummary();
    }
    refreshMissionSuggestStrip(ref);
  }

  function refreshMissionGrid(ref) {
    const grid = document.querySelector(`.rp-mission-card[data-ref="${CSS.escape(ref)}"] .rp-cards`);
    if (!grid) return;
    grid.innerHTML = '';
    renderMissionWordCards(grid, ref);
  }

  function refreshMissionSuggestStrip(ref) {
    const old = document.querySelector(`.rp-suggest-mission[data-suggest-ref="${CSS.escape(ref)}"]`);
    if (!old || !old.parentNode) return;
    const m = state.missions.find(mm => mm.ref === ref);
    if (!m) return;
    old.parentNode.replaceChild(renderMissionSuggestStrip(m), old);
  }

  function renderWordPool() {
    const box = el('div', { cls: 'rp-wordpool' });
    box.appendChild(el('div', { cls: 'h' }, [
      el('span', { cls: 't', text: '내 단어 모음' }),
      el('span', { cls: 'sub', text: '여기 추가한 단어를 각 미션에서 골라 쓰세요' }),
    ]));

    // 추가 입력 — 한글 IME composition 안전 처리
    const addRow = el('div', { cls: 'rp-add-row' });
    const input = el('input', {
      cls: 'rp-add-input',
      attrs: { type: 'text', maxlength: '12', placeholder: '내 단어 직접 추가 (12자 이내)', autocomplete: 'off' },
    });
    let isComposing = false;
    input.addEventListener('compositionstart', () => { isComposing = true; });
    input.addEventListener('compositionend', () => {
      // composition 종료 후 다음 tick에 false로 (Enter keydown과 race 방지)
      setTimeout(() => { isComposing = false; }, 0);
    });
    input.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      // 한글 입력 중 (composition) Enter는 글자 확정 신호 — 단어 추가 X
      // e.isComposing 또는 keyCode 229 (IME composing) 둘 다 체크
      if (isComposing || e.isComposing || e.keyCode === 229) return;
      addPoolWord(input);
    });
    addRow.appendChild(input);
    addRow.appendChild(el('button', {
      cls: 'btn primary rp-add-btn', text: '+ 추가',
      attrs: { type: 'button' },
      on: { click: () => addPoolWord(input) },
    }));
    box.appendChild(addRow);

    // 단어 카드들 (참고용 — 클릭해도 동작 X. 삭제만 가능)
    const grid = el('div', { cls: 'rp-pool-grid', attrs: { id: 'pool-grid' } });
    if (state.wordPool.length === 0) {
      grid.appendChild(el('div', { cls: 'rp-empty-hint', text: '아직 추가한 단어가 없어요. 위 입력칸에 단어를 적어 +추가를 눌러주세요.' }));
    } else {
      for (const sw of state.wordPool) {
        grid.appendChild(makePoolCard(sw));
      }
    }
    box.appendChild(grid);
    return box;
  }

  // 풀 카드 — 학생이 추가한 단어 1개 (× 삭제만 가능, 선택은 미션 카드에서)
  function makePoolCard(sw) {
    const card = el('div', { cls: 'rp-pool-card', attrs: { 'data-word-id': String(sw.id) } });
    card.appendChild(el('span', { cls: 'rp-card-label', text: sw.word }));
    const xBtn = el('span', {
      cls: 'rp-card-del', text: '×',
      attrs: { title: '이 단어 영구 삭제' },
    });
    xBtn.addEventListener('click', async (e) => {
      e.stopPropagation();
      if (!confirm(`'${sw.word}' 단어를 영구 삭제할까요?`)) return;
      try {
        await api(`/api/game/report/custom-words/${sw.id}`, { method: 'DELETE' });
        // 풀에서 제거
        state.wordPool = state.wordPool.filter(s => s.id !== sw.id);
        // 모든 미션 선택에서도 제거
        for (const m of state.missions) {
          getMS(m.ref).selected.delete(sw.word);
        }
        render();  // suggest 스트립도 함께 갱신됨
        toast('단어 삭제됨');
      } catch (_) {
        toast('삭제 실패');
      }
    });
    card.appendChild(xBtn);
    return card;
  }

  let _addLock = false;
  async function addPoolWord(input) {
    const raw = (input.value || '').trim().replace(/\s+/g, ' ');
    if (!raw) return;
    const added = await addPoolWordByString(raw);
    if (added) input.value = '';
  }

  // 문자열 하나를 풀에 추가 — 추천 칩 클릭·직접 입력·미래 확장 공통 진입점.
  // return: true 추가됨 / false 중복·잠금 등으로 미추가
  async function addPoolWordByString(rawIn) {
    if (_addLock) return false;
    const raw = (rawIn || '').trim().replace(/\s+/g, ' ');
    if (!raw) return false;
    if (raw.length > 12) { toast('12자 이내로 입력해주세요'); return false; }
    if (state.wordPool.some(sw => sw.word === raw)) {
      toast('이미 추가된 단어입니다');
      return false;
    }
    _addLock = true;
    const tempId = -Date.now();
    state.wordPool.unshift({ id: tempId, word: raw });
    refreshPoolGrid();
    refreshAllMissionSuggestStrips();
    refreshAllMissionGrids();
    try {
      const resp = await api('/api/game/report/custom-words', {
        method: 'POST',
        body: { kind: WORD_KIND, word: raw },
      });
      const realId = resp && resp.id;
      if (realId) {
        const idx = state.wordPool.findIndex(s => s.id === tempId);
        if (idx >= 0) state.wordPool[idx] = { id: realId, word: raw };
        refreshPoolGrid();
        refreshAllMissionGrids();
      }
    } catch (_) { /* UI는 이미 반영됨 */ }
    setTimeout(() => { _addLock = false; }, 250);
    return true;
  }

  // 모든 미션 카드의 추천 스트립 갱신 — 직접 입력이나 삭제 시 호출
  function refreshAllMissionSuggestStrips() {
    for (const m of state.missions) refreshMissionSuggestStrip(m.ref);
  }

  function refreshPoolGrid() {
    const grid = $('pool-grid');
    if (!grid) return;
    grid.innerHTML = '';
    if (state.wordPool.length === 0) {
      grid.appendChild(el('div', { cls: 'rp-empty-hint', text: '아직 추가한 단어가 없어요. 위 입력칸에 단어를 적어 +추가를 눌러주세요.' }));
    } else {
      for (const sw of state.wordPool) grid.appendChild(makePoolCard(sw));
    }
  }

  function refreshAllMissionGrids() {
    for (const m of state.missions) {
      const grid = document.querySelector(`.rp-mission-card[data-ref="${CSS.escape(m.ref)}"] .rp-cards`);
      if (grid) {
        grid.innerHTML = '';
        renderMissionWordCards(grid, m.ref);
      }
    }
  }

  function renderMissionWordCards(grid, ref) {
    const ms = getMS(ref);
    if (state.wordPool.length === 0) {
      grid.appendChild(el('div', { cls: 'rp-empty-hint sm', text: '위에 단어를 먼저 추가하세요' }));
      return;
    }
    for (const sw of state.wordPool) {
      const card = el('button', {
        cls: 'rp-card keyword' + (ms.selected.has(sw.word) ? ' on' : ''),
        attrs: { type: 'button', 'data-word': sw.word },
        text: sw.word,
      });
      card.addEventListener('click', () => toggleSelect(ref, sw.word, card));
      grid.appendChild(card);
    }
  }

  function renderMissionCard(m, idx) {
    const card = el('div', { cls: 'rp-mission-card', attrs: { 'data-ref': m.ref } });

    // 미션 헤더
    card.appendChild(el('div', { cls: 'rp-mission-head' }, [
      el('div', { cls: 'lab', text: `${idx + 1}번째 미션 · ${m.minutes || ''}분` }),
      el('h2', { text: m.name }),
    ]));

    // ── 이 미션 추천 단어 (미션 이름·카테고리 + 학년 감정/활동) ──
    card.appendChild(renderMissionSuggestStrip(m));

    // 단어 선택 영역 (위 단어 풀에서 미션별 독립 선택)
    const wordSection = el('div', { cls: 'rp-section' });
    wordSection.appendChild(el('div', { cls: 'h' }, [
      el('span', { cls: 't', text: '이 미션에 쓸 단어' }),
      el('span', { cls: 'sub', text: '위 풀에서 클릭으로 선택 / 해제' }),
    ]));
    const grid = el('div', { cls: 'rp-cards' });
    renderMissionWordCards(grid, m.ref);
    wordSection.appendChild(grid);
    card.appendChild(wordSection);

    // 본문 textarea
    const bodyWrap = el('div', { cls: 'rp-body-wrap' });
    bodyWrap.appendChild(el('div', { cls: 'rp-body-head' }, [
      el('span', { cls: 't', text: '오늘 미션 회고' }),
      el('span', { cls: 'sub', text: '직접 쓰거나, 위에서 단어 3개+ 선택 후 AI 보조' }),
    ]));
    const ta = el('textarea', {
      cls: 'rp-body-ta',
      attrs: {
        rows: '6',
        placeholder: '오늘 이 미션에서 무엇을 배웠는지 자유롭게 적어보세요',
        id: `ta-${cssId(m.ref)}`,
      },
    });
    const ms = getMS(m.ref);
    ta.value = ms.body || '';
    ta.addEventListener('input', () => {
      ms.body = ta.value;
      updateSaveSummary();
    });
    bodyWrap.appendChild(ta);

    // AI 보조 버튼
    const aiActions = el('div', { cls: 'rp-ai-actions' });
    const aiBtn = el('button', {
      cls: 'btn ghost',
      html: '<svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" style="vertical-align:-2px;margin-right:6px"><path d="M12 1.5l2.4 7L22 11l-7.6 2.5L12 21.5l-2.4-8L2 11l7.6-2.5L12 1.5z"/></svg>AI 보조로 본문 채우기 (단어 3개 이상)',
      attrs: { type: 'button', id: `ai-btn-${cssId(m.ref)}` },
      on: { click: () => callAI(m.ref, ta) },
    });
    aiBtn.disabled = ms.selected.size < AI_MIN_WORDS;
    aiActions.appendChild(aiBtn);
    bodyWrap.appendChild(aiActions);

    // 사진 첨부 (미션당 최대 3장)
    bodyWrap.appendChild(renderPhotoStrip(m.ref));

    card.appendChild(bodyWrap);
    return card;
  }

  // ── 사진 첨부 스트립 ──
  function renderPhotoStrip(ref) {
    const ms = getMS(ref);
    const strip = el('div', { cls: 'rp-photos', attrs: { 'data-photos-ref': ref } });
    (ms.images || []).forEach((u, n) => {
      const ph = el('div', { cls: 'rp-photo' });
      const img = el('img'); img.src = u; img.alt = '';
      const del = el('button', { cls: 'del', text: '✕', attrs: { type: 'button', title: '사진 삭제' } });
      del.addEventListener('click', () => {
        ms.images.splice(n, 1);
        refreshPhotoStrip(ref);
      });
      ph.appendChild(img); ph.appendChild(del); strip.appendChild(ph);
    });
    if ((ms.images || []).length < 3) {
      const label = el('label', { cls: 'rp-photo-add', html: '📷<br>사진' });
      const input = el('input');
      input.type = 'file'; input.accept = 'image/*'; input.style.display = 'none';
      input.addEventListener('change', () => uploadReportPhoto(ref, input));
      label.appendChild(input);
      strip.appendChild(label);
    }
    return strip;
  }
  function refreshPhotoStrip(ref) {
    const old = root.querySelector(`[data-photos-ref="${CSS.escape(ref)}"]`);
    if (old) old.replaceWith(renderPhotoStrip(ref));
  }
  async function uploadReportPhoto(ref, input) {
    const f = input.files && input.files[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { toast('5MB 이하 사진만 올릴 수 있어요'); input.value = ''; return; }
    try {
      const fd = new FormData(); fd.append('file', f);
      const r = await fetch('/api/game/report/upload-image', {
        method: 'POST', credentials: 'same-origin', body: fd,
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.url) { toast(d.detail || '사진 업로드에 실패했어요'); return; }
      const ms = getMS(ref);
      (ms.images = ms.images || []).push(d.url);
      toast('📷 사진을 붙였어요');
    } catch (_) { toast('연결에 문제가 있어요'); }
    finally { refreshPhotoStrip(ref); }
  }

  function toggleSelect(ref, word, btn) {
    const ms = getMS(ref);
    if (ms.selected.has(word)) {
      ms.selected.delete(word);
      btn.classList.remove('on');
    } else {
      ms.selected.add(word);
      btn.classList.add('on');
    }
    const aiBtn = $(`ai-btn-${cssId(ref)}`);
    if (aiBtn) aiBtn.disabled = ms.selected.size < AI_MIN_WORDS;
    updateSaveSummary();
  }

  function updateSaveSummary() {
    const summary = $('save-summary');
    if (!summary) return;
    const total = state.missions.length;
    const written = state.missions.filter(m => (getMS(m.ref).body || '').trim().length > 0).length;
    summary.innerHTML = `작성 <b>${written}</b> / 전체 <b>${total}</b> 미션`;
  }

  async function callAI(ref, ta) {
    const ms = getMS(ref);
    const words = Array.from(ms.selected);
    if (words.length < AI_MIN_WORDS) { toast(`단어 ${AI_MIN_WORDS}개 이상 선택`); return; }

    const aiBtn = $(`ai-btn-${cssId(ref)}`);
    if (aiBtn) { aiBtn.disabled = true; aiBtn.textContent = 'AI 작성 중…'; }

    try {
      const resp = await api('/api/game/report/ai-draft', {
        method: 'POST',
        body: { mission_ref: ref, shot_words: words },
      });
      ms.aiDraft = resp.draft;
      ms.body = resp.draft;
      ta.value = resp.draft;
      ms.aiRegenLeft = (resp.regen_left ?? Math.max(0, ms.aiRegenLeft - 1));
      if (aiBtn) {
        aiBtn.disabled = false;
        const label = resp.is_stub ? '⚠ AI 키 미설정 (임시 작성)' : `↻ 다시 작성 (${ms.aiRegenLeft}회 남음)`;
        aiBtn.innerHTML = '<svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" style="vertical-align:-2px;margin-right:6px"><path d="M12 1.5l2.4 7L22 11l-7.6 2.5L12 21.5l-2.4-8L2 11l7.6-2.5L12 1.5z"/></svg>' + label;
      }
      updateSaveSummary();
      ta.focus();
    } catch (e) {
      const detail = (e.data && e.data.detail) || '네트워크 오류';
      toast('AI 작성 실패: ' + detail);
      if (aiBtn) { aiBtn.disabled = false; aiBtn.textContent = '재시도'; }
    }
  }

  async function saveAll() {
    const writtenMissions = state.missions.filter(m => (getMS(m.ref).body || '').trim().length > 0);
    if (writtenMissions.length === 0) {
      if (!confirm('아무 본문도 작성되지 않았어요. 그래도 종료할까요?')) return;
      location.href = '/lobby.html';
      return;
    }
    const btn = $('save-all-btn');
    if (btn) { btn.disabled = true; btn.textContent = '저장 중…'; }

    let ok = 0, fail = 0;
    for (let i = 0; i < state.missions.length; i++) {
      const m = state.missions[i];
      const ms = getMS(m.ref);
      const body = (ms.body || '').trim();
      if (!body) continue;
      const words = Array.from(ms.selected);
      try {
        await api('/api/game/report/today', {
          method: 'POST',
          body: {
            mission_ref: m.ref,
            shot_words: words,
            ai_draft: ms.aiDraft,
            body,
            image_urls: (ms.images || []).slice(0, 3),
            session_id: SESSION_ID,
            seq: i,
          },
        });
        ok += 1;
      } catch (_) { fail += 1; }
    }

    if (fail === 0) {
      toast(`✓ ${ok}개 미션 회고 저장 완료`);
      setTimeout(() => { location.href = '/lobby.html'; }, 1000);
    } else {
      toast(`⚠ ${ok}개 저장 / ${fail}개 실패`);
      if (btn) { btn.disabled = false; btn.textContent = '✓ 모두 저장하고 로비로 →'; }
    }
  }

  // === 부팅 ===
  async function boot() {
    let me, today;
    try {
      me = await api('/api/auth/me');
      if (!me) { location.href = '/'; return; }
      state.grade = me.grade || '';
      const w = $('who-name');
      if (w) w.textContent = (me.name || 'PILOT').slice(0, 10);
      // 회차 지정 ?session=N 있으면 그 회차 미션·리포트만 (POST에도 session_id 함께 전송)
      SESSION_ID = readSessionFromUrl();
      const sessionPath = SESSION_ID
        ? `/api/game/report/today?session=${SESSION_ID}`
        : '/api/game/report/today';
      today = await api(sessionPath);
      // 학생 추가 단어 — 통합 1 풀로 로드 (kind 무시, 중복 제거)
      try {
        const cw = await api('/api/game/report/custom-words');
        if (cw && Array.isArray(cw.items)) {
          const seen = new Set();
          for (const it of cw.items) {
            if (seen.has(it.word)) continue;
            seen.add(it.word);
            state.wordPool.push({ id: it.id, word: it.word });
          }
        }
      } catch (_) {}
    } catch (e) {
      if (e.status === 401) { location.href = '/'; return; }
      root.innerHTML = '';
      root.appendChild(el('div', { cls: 'empty', text: '초기화 실패 — 새로고침해주세요' }));
      return;
    }

    if (!today.can_play) {
      root.innerHTML = '';
      root.appendChild(el('div', { cls: 'empty', text: today.reason || '아직 수업이 끝나지 않았어요' }));
      return;
    }

    state.missions = today.missions || [];
    // 추천단어 — 백엔드 단일 소스에서 미리 받아 캐시 (PC·모바일 동일 결과 보장)
    try {
      const refs = state.missions.map((m) => m.ref).filter(Boolean);
      if (refs.length) {
        const sw = await api('/api/game/report/suggest-words', {
          method: 'POST', body: { mission_refs: refs },
        });
        for (const it of (sw && sw.items) || []) {
          state.suggestCache[it.mission_ref] = {
            keyword: it.keyword || [], emotion: it.emotion || [], activity: it.activity || [],
          };
        }
      }
    } catch (_) { /* 실패해도 렌더는 진행 (추천 칩만 비어 보임) */ }
    // 이전 작성본 사전 채움
    const items = today.items || [];
    for (const it of items) {
      if (!it.mission_ref) continue;
      state.existingByRef[it.mission_ref] = it;
      const ms = getMS(it.mission_ref);
      ms.body = it.body || '';
      ms.images = (it.image_urls || []).slice(0, 3);
      ms.aiDraft = it.ai_draft || null;
      ms.aiRegenLeft = Math.max(0, AI_DAILY_LIMIT_PER_MISSION - (it.ai_calls || 0));
      for (const w of (it.shot_words || [])) ms.selected.add(w);
    }

    render();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
