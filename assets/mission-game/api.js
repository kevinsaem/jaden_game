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
  // 광장 (본인 작품 제외)
  if (plaza?.items) {
    const myName = me?.name;
    for (const p of plaza.items) {
      if (myName && p.author_name === myName) continue;
      const descBits = [];
      if (p.author_name) descBits.push(`by ${p.author_name}`);
      if (typeof p.likes_count === 'number' && p.likes_count > 0) descBits.push(`♥ ${p.likes_count}`);
      pool.push({
        id: `pl-${p.id}`, type:'plaza', ref:`plaza:${p.id}`,
        name: p.title, cat:'c-plaza',
        desc: descBits.join(' · ') || '광장 작품 감상',
        minutes: 25, difficulty: 2,
        // 학생 업로드 썸네일 — mission-pick 카드 배경에 사용 (없으면 cat-plaza.svg 폴백)
        thumbnail_url: p.thumbnail_url || null,
      });
    }
  }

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
