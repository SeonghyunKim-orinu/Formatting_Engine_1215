// 화면 상태 하나와 브라우저 저장소. 모든 모듈이 이 S를 함께 읽고 바꾼다(전역 변수 대신).

/** 브라우저 저장소(localStorage, 접두 ebf-dash:) — 막혀 있으면 조용히 넘어간다. */
export const store = {
  get(k){ try { return localStorage.getItem("ebf-dash:" + k); } catch(e){ return null; } },
  set(k, v){ try { localStorage.setItem("ebf-dash:" + k, v); } catch(e){} }
};

export const S = {
  data: {docs: [], brf: {}},      // dashboard_data.py가 만든 data.json
  D: null,                        // 지금 문서
  page: 0,                        // 지금 점자 쪽 (0부터)
  index: null,                    // 대응 색인: 열쇠 → 원문·UEB 요소
  maps: null,                     // 대응 계산 색인(mapping.buildMaps): 점자 줄 → 열쇠, 문장 → 낱말
  current: null,                  // 강조 중인 열쇠
  view: store.get("view") === "brf" ? "brf" : "uni",
  goldView: "engine",             // 골든: 엔진 | 정답
  markAt: null,                   // 검증 패널에서 고른 자리
  tab: store.get("tab") || "checks",
  chip: "all",
};
