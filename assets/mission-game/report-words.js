// REPORT DOGFIGHT — 단어 풀 + 미션→키워드 추출
// 카테고리 색은 mission-game enemies와 동일하게 사용


// === 감정·소감 (WAVE 1, 보라 c-creat) ===
const EMOTION_WORDS = [
  '재밌었다', '어려웠다', '신기했다', '헷갈렸다', '뿌듯했다',
  '흥미로웠다', '답답했다', '지루했다', '집중됐다', '졸렸다',
  '자신감붙었다', '막막했다', '깜짝놀랐다', '뭉클했다', '쉬웠다',
  '복잡했다', '편안했다', '긴장됐다', '잘됐다', '아쉬웠다',
];

// === 상황·과정 (WAVE 2, 그린 c-train) ===
const SITUATION_WORDS = [
  '처음해봤다', '익숙해졌다', '친구가도왔다', '혼자해냈다', '선생님께물었다',
  '오류가났다', '검색했다', '예시를봤다', '다시읽었다', '실수했다',
  '시간이부족했다', '여러번시도했다', '바로풀었다', '천천히해봤다', '메모했다',
];

// === 미션 카테고리별 키워드 사전 (WAVE 3, 시안 c-code) ===
const KEYWORDS_BY_CAT = {
  'c-code':     ['변수', '조건문', '반복문', '함수', '리스트', '문자열', '디버깅', '주석', '들여쓰기', '실행'],
  'c-build':    ['아이디어', '설계', '조립', '완성', '수정', '시연', '발표', '협업', '도구', '재료'],
  'c-creat':    ['상상', '스케치', '색감', '구도', '표현', '메시지', '연출', '제목', '아이디어', '실험'],
  'c-train':    ['반복', '속도', '정확도', '집중', '연습량', '단계', '오답', '복습', '점수', '루틴'],
  'c-mentor':   ['질문', '피드백', '조언', '예시', '시범', '확인', '교정', '격려', '목표', '개선'],
  'c-team':     ['역할분담', '의견', '협력', '회의', '담당', '진행', '도움', '약속', '시너지', '결과물'],
  'c-textbook': ['예제', '개념', '실습', '문제', '풀이', '해설', '단원', '연습문제', '복습', '응용'],
  'c-plaza':    ['감상', '아이디어', '벤치마킹', '응원', '댓글', '좋아요', '발견', '영감', '도전', '공유'],
};

// 교재 제목에서 핵심어 추출 (간단)
function keywordsFromTextbookTitle(title) {
  if (!title) return [];
  // 첫 단어 + 길이 4자 이상 단어들
  const tokens = title
    .replace(/[\[\](){}.,!?·]/g, ' ')
    .split(/\s+/)
    .filter((t) => t.length >= 2 && t.length <= 8);
  return tokens.slice(0, 3);
}

/**
 * 오늘 등록한 미션들에서 키워드 풀 생성
 * @param {Array} todayMissions  /api/game/report/today 응답의 missions
 * @returns {Array<{word, source}>}
 */
export function buildKeywordPool(todayMissions) {
  const seen = new Set();
  const pool = [];
  function add(word, source) {
    if (!word || seen.has(word)) return;
    seen.add(word);
    pool.push({ word, source });
  }
  for (const m of todayMissions || []) {
    // 미션 자체 이름은 거의 그대로 (간단하지만 강력)
    const name = (m.name || '').trim();
    if (name) add(name.slice(0, 8), 'name');
    // 카테고리별 키워드 1~2개
    const cat = m.cat;
    const kws = KEYWORDS_BY_CAT[cat] || [];
    const pick = [...kws].sort(() => Math.random() - 0.5).slice(0, 2);
    for (const kw of pick) add(kw, cat);
    // 교재 title 토큰
    if (cat === 'c-textbook') {
      for (const t of keywordsFromTextbookTitle(name)) add(t, 'tb-title');
    }
  }
  return pool;
}

/**
 * 3웨이브 단어 풀 — 한 미션에 대한 풀 (각 ref마다 고유 prefix로 중복 방지)
 *   { id, ref, name, cat, minutes, difficulty }
 */
export function buildWordCardPoolForMission(mission, missionPrefix) {
  // ref prefix로 미션마다 다른 풀 = 같은 단어 다른 미션에서 재사용 가능
  const px = missionPrefix || (mission?.ref || 'm');
  const make = (word, cat, src) => ({
    id: `${px}-${src}-${word}`,
    ref: `${px}::word:${word}`,
    name: word,
    cat,
    minutes: 0,
    difficulty: 1,
    _wordSource: src,
  });
  const emotion = EMOTION_WORDS.map((w) => make(w, 'c-creat', 'emotion'));
  const situation = SITUATION_WORDS.map((w) => make(w, 'c-train', 'situation'));
  // 키워드는 그 미션만 (전체 풀 X)
  const seen = new Set();
  const kws = [];
  // 미션 이름 자체
  const nm = (mission?.name || '').trim();
  if (nm) { kws.push({ word: nm.slice(0, 8), source: 'name' }); seen.add(nm.slice(0, 8)); }
  // 카테고리 키워드 4개
  const catKws = KEYWORDS_BY_CAT[mission?.cat] || [];
  for (const k of [...catKws].sort(() => Math.random() - 0.5).slice(0, 5)) {
    if (!seen.has(k)) { kws.push({ word: k, source: mission.cat }); seen.add(k); }
  }
  // 교재 제목 토큰
  if (mission?.cat === 'c-textbook') {
    for (const t of keywordsFromTextbookTitle(nm)) {
      if (!seen.has(t)) { kws.push({ word: t, source: 'tb-title' }); seen.add(t); }
    }
  }
  const keywords = kws.map((k) =>
    make(k.word, mission?.cat || 'c-code', 'keyword')
  );
  return { emotion, situation, keywords };
}

/**
 * 리포트 모드용 3 웨이브 정의 (mission waves와 동일 모양, 다른 가중치)
 */
export const REPORT_WAVES = [
  {
    name: 'EMOTION',
    label: '느낌·감정',
    sub: '오늘 든 기분을 격추',
    targetKills: 4,
    spawnIntervalMs: [2800, 4200],
    maxConcurrent: 2,
    poolKey: 'emotion',
  },
  {
    name: 'SITUATION',
    label: '상황·과정',
    sub: '어떤 일이 있었는지',
    targetKills: 4,
    spawnIntervalMs: [2400, 3800],
    maxConcurrent: 2,
    poolKey: 'situation',
  },
  {
    name: 'KEYWORD',
    label: '오늘의 키워드',
    sub: '미션에서 나온 단어',
    targetKills: 5,
    spawnIntervalMs: [2000, 3400],
    maxConcurrent: 3,
    poolKey: 'keywords',
  },
];
