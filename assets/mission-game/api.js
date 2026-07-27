// MISSION DOGFIGHT — 백엔드 fetch + 카드 풀 구성 (M1)
// 사장님 정책 (2026-06-25): 활동 카드 제거 — 소속 센터 기본교재 + 광장 작품만
//
// 호환성을 위해 ACTIVITY_CARDS export는 빈 배열로 남겨둠 (외부에서 import 시 안전)

async function safeJson(path) {
  try {
    const r = await fetch(path, { credentials:'same-origin' });
    if (!r.ok) return null;
    return await r.json();
  } catch { return null; }
}

export async function loadGameContext() {
  const [me, lobby, textbooks, plaza, popularity] = await Promise.all([
    safeJson('/api/auth/me'),
    safeJson('/api/game/lobby'),
    safeJson('/api/game/textbooks'),
    safeJson('/api/game/plaza/items?limit=60&sort=latest'),
    safeJson('/api/game/mission/popularity?days=30'),
  ]);
  return { me, lobby, textbooks, plaza, popularity };
}

// 외부 호환용 빈 배열 (구 코드가 import해도 안전)
export const ACTIVITY_CARDS = [];

/**
 * 카드 풀 구성 — 소속 센터 기본교재 + 광장 작품만 (활동 제거 2026-06-25).
 * 정렬: 최근 30일 수강생 선택 횟수 내림차순 (popularity), 동률은 이름순.
 */
export function buildCardPool({ textbooks, plaza, me, popularity }) {
  const pool = [];
  // 교재 (연구노트 작성 자동 슬롯이라 제외)
  if (textbooks?.items) {
    for (const t of textbooks.items) {
      if (t.title === '연구노트 작성') continue;
      const levelLabel = ({ basic:'기초', intermediate:'중급', advanced:'심화' })[t.level] || '';
      const descBits = [];
      if (levelLabel) descBits.push(levelLabel);
      if (t.category) descBits.push(t.category);
      pool.push({
        id: `tb-${t.id}`, type:'textbook', ref:`textbook:${t.id}`,
        name: t.title, cat:'c-textbook',
        desc: descBits.join(' · ') || '교재로 진행',
        minutes: t.suggested_minutes || 25,
        difficulty: t.suggested_difficulty || 1,
      });
    }
  }
  // 나만의 미션 — AI 맞춤 학습(지식 탐험) 한 차시(15분). 계획에 추가 + 카드에서 바로 열기.
  // 사장님 2026-07-27: 계획세우기에서 선택 가능하게. 15분 카드 = 수강권 분 규칙 정합.
  pool.push({
    id: 'my-mission', type:'mine', ref:'activity:my-mission',
    name:'나만의 미션', cat:'c-creat',
    desc:'AI가 만든 나만의 학습 미션 한 차시(15분)',
    minutes: 15, difficulty: 1, fixed: true, link:'/missions.html',
  });

  // 메이커광장 체험 — 단일 고정 미션(20분).
  // 사장님 2026-07-24: 개별 작품 '체험'이 무의미한 게임 시간으로 변질 → 작품 카드를 제거하고
  // "메이커광장 체험" 미션 하나로 대체(광장을 둘러보며 좋아요·피드백을 남기는 시간).
  pool.push({
    id: 'maker-plaza', type:'plaza', ref:'activity:maker-plaza',
    name:'메이커광장 체험', cat:'c-plaza',
    desc:'친구들의 작품을 둘러보고 좋아요·피드백을 남겨요',
    minutes: 20, difficulty: 1, fixed: true, thumbnail_url: null,
  });

  // ── 인기순 정렬 (최근 30일 선택 카운트, 내림차순) ──
  // popularity = { counts: { "textbook:23": 87, "plaza:17": 12, ... } }
  const counts = (popularity && popularity.counts) || {};
  for (const card of pool) {
    card.popularity = counts[card.ref] || 0;
  }
  pool.sort((a, b) => {
    if (b.popularity !== a.popularity) return b.popularity - a.popularity;
    // 동률: 이름 가나다 순
    return (a.name || '').localeCompare(b.name || '', 'ko');
  });
  return pool;
}

// Fisher-Yates 셔플
export function shuffle(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
