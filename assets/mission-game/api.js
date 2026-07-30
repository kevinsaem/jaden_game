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
  const [me, lobby, textbooks, plaza, popularity, journeys] = await Promise.all([
    safeJson('/api/auth/me'),
    safeJson('/api/game/lobby'),
    safeJson('/api/game/textbooks'),
    safeJson('/api/game/plaza/items?limit=60&sort=latest'),
    safeJson('/api/game/mission/popularity?days=30'),
    safeJson('/api/explore/journeys'),   // 나만의 미션(지식 탐험) 목록
  ]);
  return { me, lobby, textbooks, plaza, popularity, journeys };
}

// 외부 호환용 빈 배열 (구 코드가 import해도 안전)
export const ACTIVITY_CARDS = [];

/**
 * 카드 풀 구성 — 소속 센터 기본교재 + 광장 작품만 (활동 제거 2026-06-25).
 * 정렬: 최근 30일 수강생 선택 횟수 내림차순 (popularity), 동률은 이름순.
 */
export function buildCardPool({ textbooks, plaza, me, popularity, journeys }) {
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
  // 나만의 미션 — 학생이 실제 만든 지식 탐험 미션들(진행 중 active/paused). 한 차시(15분).
  // 사장님 2026-07-27: 계획세우기에서 선택 가능하게. 15분 카드 = 수강권 분 규칙 정합.
  // 사장님 2026-07-29: 정적 안내카드 1장 대신, 학생이 만든 미션마다 카드 1장씩 실제 표시.
  //   진행 중인 것만(active/paused). 카드 클릭 → 그 미션 이어하기(/explore-p0.html?journey=id).
  const myJourneys = ((journeys && journeys.journeys) || [])
    .filter(j => j.status === 'active' || j.status === 'paused');
  if (myJourneys.length) {
    for (const j of myJourneys) {
      const done = j.n_completed || 0;
      const total = j.n_units || j.n_planned || 0;
      const progress = total ? `진행 ${done}/${total}차시` : '진행 중';
      pool.push({
        id: `mine-${j.id}`, type:'mine', ref:`explore:${j.id}`,
        name: j.title || '나만의 미션', cat:'c-creat',
        desc: `${progress} · 이어서 한 차시(15분)`,
        minutes: 15, difficulty: 1, link:`/explore-p0.html?journey=${j.id}`,
      });
    }
  } else {
    // 아직 만든 미션이 없으면 만들러 가는 안내 카드 1장(계획엔 담기지 않는 안내용).
    pool.push({
      id: 'my-mission', type:'mine', ref:'activity:my-mission',
      name:'나만의 미션 만들기', cat:'c-creat',
      desc:'AI와 함께 나만의 학습 미션을 만들어 보세요',
      minutes: 15, difficulty: 1, fixed: true, link:'/missions.html',
    });
  }

  // 메이커광장 카드 제거 — 사장님 2026-07-29: 전체 탭에서 메이커광장 작품/체험이 선택되지 않도록 제외.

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
