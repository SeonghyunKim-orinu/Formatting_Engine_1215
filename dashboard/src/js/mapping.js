// 대응 계산(순수 함수, DOM 없음): 낱말 · 문장 · 블록 ↔ 점자 줄. 파이썬이 준 칸 기록(cells)만으로 찾는다.
// 열쇠: "w{unit}.{k}" 낱말, "u{unit}" 블록 단위, "f{unit}" 골든 시험 장치, "e{id}" 엔진 요소.

/** 문서 하나의 색인: 점자 줄 → 그 줄의 열쇠·엔진 요소, 문장 → 낱말 번호 */
export function buildMaps(D){
  const byLine = new Map();                       // "p,l" → {keys:Set, elements:Set}
  const at = (p, l) => {
    const k = `${p},${l}`;
    if (!byLine.has(k)) byLine.set(k, {keys: new Set(), elements: new Set()});
    return byLine.get(k);
  };
  (D.cells || []).forEach((page, pi) => (page || []).forEach((line, li) => (line || []).forEach(ref => {
    if (!ref) return;
    const slot = at(pi + 1, li + 1);
    if (ref[0] === "e"){
      const e = D.elements[+ref.slice(1)];
      slot.elements.add(+ref.slice(1));
      if (e && e.word) slot.keys.add(`w${e.word[0]}.${e.word[1]}`);   // 줄 끝 ⠤ 등 낱말에 붙은 요소
    } else slot.keys.add(ref);
  })));
  const sentWords = new Map();                    // "uid.s" → [k…]
  D.units.forEach((u, uid) => (u.words || []).forEach((w, k) => {
    const sk = `${uid}.${w.s}`;
    if (!sentWords.has(sk)) sentWords.set(sk, []);
    sentWords.get(sk).push(k);
  }));
  return {byLine, sentWords};
}

/** 열쇠가 차지한 결과 칸 [[p,l,c]…] — 낱말은 붙은 엔진 요소(나눈 꼴 ⠤ 등)까지 */
export function cellsOfKey(D, key){
  if (key[0] === "w"){
    const [uid, k] = key.slice(1).split(".").map(Number);
    const w = D.units[uid].words[k];
    const out = [...(w.cells || [])];
    D.elements.forEach(e => { if (e.word && e.word[0] === uid && e.word[1] === k) out.push(...e.cells); });
    return out;
  }
  if (key[0] === "u") return D.units[+key.slice(1)].cells || [];
  if (key[0] === "f") return D.units[+key.slice(1)].filler_cells || [];
  if (key[0] === "e") return D.elements[+key.slice(1)].cells || [];
  return [];
}

/** 낱말 열쇠 → 같은 문장 낱말 열쇠들 (낱말 열쇠가 아니면 빈 목록) */
export function sentenceKeys(D, maps, key){
  if (key[0] !== "w") return [];
  const [uid, k] = key.slice(1).split(".").map(Number);
  const w = D.units[uid].words[k];
  return (maps.sentWords.get(`${uid}.${w.s}`) || []).map(j => `w${uid}.${j}`);
}

/** 블록(IR 노드) → 그 블록의 열쇠들: 낱말 대응이면 낱말, 아니면 블록 단위, 골든 시험 장치 */
export function blockKeys(D, n){
  const keys = [];
  for (const uid of D.nodes[n].units){
    const u = D.units[uid];
    if (u.filler_cells && u.filler_cells.length) keys.push(`f${uid}`);
    if (u.mode === "word") u.words.forEach((w, k) => keys.push(`w${uid}.${k}`));
    else keys.push(`u${uid}`);
  }
  return keys;
}

/** 칸 목록 → 차지한 줄 [[p,l]…] (쪽·줄 차례) */
export function linesOf(cells){
  const seen = new Map();
  for (const [p, l] of cells) seen.set(`${p},${l}`, [p, l]);
  return [...seen.values()].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
}

/** [[p,l]…] → "2쪽 4~7줄, 3쪽 1줄" (이어지는 줄은 묶음) */
export function linesText(lines){
  if (!lines.length) return "결과에 없음";
  const parts = [];
  let cur = null;
  for (const [p, l] of lines){
    if (cur && cur.p === p && l === cur.b + 1){ cur.b = l; continue; }
    cur = {p, a: l, b: l}; parts.push(cur);
  }
  let lastP = null;
  return parts.map(g => { const s = (g.p !== lastP ? `${g.p}쪽 ` : "") + (g.a === g.b ? `${g.a}줄` : `${g.a}~${g.b}줄`); lastP = g.p; return s; }).join(", ");
}

/** 점자 한 줄 → 그 줄의 열쇠(원문 차례)와 엔진 요소 */
export function lineMembers(D, maps, p, l){
  const slot = maps.byLine.get(`${p},${l}`) || {keys: new Set(), elements: new Set()};
  const order = key => {                           // 원문 차례: 블록 → 단위 → 낱말
    const [uid, k] = key.slice(1).split(".").map(Number);
    return [D.units[uid].node, uid, Number.isNaN(k) ? -1 : k];
  };
  const keys = [...slot.keys].sort((a, b) => {
    const x = order(a), y = order(b);
    return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
  });
  const elements = [...slot.elements].map(id => D.elements[id]).filter(e => !e.word);
  return {keys, elements};
}
