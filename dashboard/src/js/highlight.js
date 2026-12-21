// 낱말 대응 강조와 말풍선: 원문 · UEB · 지면의 같은 낱말을 함께 칠한다.
import {S} from "./state.js";
import {$, KIND_NAMES, cellsText, esc, show} from "./format.js";
import {keyOfRef} from "./source.js";

export function clearHL(){
  document.querySelectorAll(".on,.blkon").forEach(el => el.classList.remove("on", "blkon"));
  $("jump").classList.remove("show");
}

/** 열쇠 "w3.5" | "u3" | "f3" | "e7" → 말풍선 글과 결과 칸 */
export function wordInfo(key){
  const D = S.D;
  if (key[0] === "w"){
    const [uid, k] = key.slice(1).split(".").map(Number);
    const u = D.units[uid], w = u.words[k], n = D.nodes[u.node];
    const sub = n.units.length > 1 ? (u.kind === "footnote" ? ` 단락 ${u.part + 1}` : ` 항목 ${u.item + 1}`) : "";
    return {u, w, cells: w.cells, html:
      `블록 ${u.node}(${esc(KIND_NAMES[u.kind] || u.kind)})${sub} · 문장 ${w.s + 1} · 낱말 ${k + 1}: ` +
      `<code>${esc(w.t)}</code> → <code>${esc(show(w.b))}</code> · 결과 ${esc(cellsText(w.cells))}` +
      (u.role === "uncompared" ? `<br>시험 장치(골든): ${esc(u.role_note)}` : "")};
  }
  if (key[0] === "f"){
    const u = D.units[+key.slice(1)];
    return {u, cells: u.filler_cells || [], html: `시험 장치(골든): 블록 ${u.node} — ${esc(u.role_note || "")} · 결과 ${esc(cellsText(u.filler_cells || []))}`};
  }
  if (key[0] === "u"){
    const u = D.units[+key.slice(1)];
    const head = `블록 ${u.node}(${esc(KIND_NAMES[u.kind] || u.kind)})`;
    const body = u.mode === "engine" ? "엔진이 만든 블록" : "낱말 대응 불가: " + esc(u.reason || "낱말 밖 칸(빈칸 등)");
    return {u, cells: u.cells, html: `${head} · ${body} · 결과 ${esc(cellsText(u.cells))}`};
  }
  const e = D.elements[+key.slice(1)];
  let html = `엔진 요소: ${esc(e.desc)} <code>${esc(show(e.braille))}</code> · ${esc(cellsText(e.cells))}`;
  if (e.word){ const wi = wordInfo(`w${e.word[0]}.${e.word[1]}`); html += `<br>붙은 낱말 — ${wi.html}`; }
  return {e, cells: e.cells, html};
}

export function highlight(key, scroll){
  const D = S.D;
  clearHL();
  S.current = key;
  const isUnit = key[0] === "u" || key[0] === "f";
  const linkKey = key[0] === "e" ? keyOfRef(key) : key;
  for (const m of [S.index.src, S.index.ueb]){
    for (const el of (m.get(linkKey) || [])){ el.classList.add("uf".includes(linkKey[0]) ? "blkon" : "on"); if (scroll) el.scrollIntoView({block:"nearest"}); }
  }
  // 우측: 같은 낱말의 칸 (나눈 꼴 조각, 줄 끝 ⠤ 포함)
  const info = wordInfo(linkKey[0] === "e" ? key : linkKey);
  const want = new Set();
  const addCells = cells => cells && cells.forEach(([p,l,c]) => want.add(`${p},${l},${c}`));
  addCells(info.cells);
  if (linkKey[0] === "w"){
    const [uid, k] = linkKey.slice(1).split(".").map(Number);
    D.elements.forEach(e => { if (e.word && e.word[0] === uid && e.word[1] === k) addCells(e.cells); });
  }
  if (key[0] === "e") addCells(D.elements[+key.slice(1)].cells);
  let onPage = false;
  document.querySelectorAll("#sheet .c").forEach(el => { if (want.has(el.dataset.p)){ el.classList.add(isUnit ? "blkon" : "on"); onPage = true; } });
  const pages = [...new Set([...want].map(s => +s.split(",")[0]))].sort((a,b) => a - b);
  if (!onPage && pages.length){
    const j = $("jump");
    j.innerHTML = `${key[0] === "e" ? "이 요소는" : "uf".includes(key[0]) ? "이 블록은" : "이 낱말은"} ${pages.map(p => `<a data-go="${p}">${p}쪽 → 이동</a>`).join(" · ")}`;
    j.classList.add("show");
  }
  return info;
}

export function showTip(html, x, y){
  const t = $("tip"); t.innerHTML = html; t.style.display = "block";
  const r = t.getBoundingClientRect();
  t.style.left = Math.min(x + 14, innerWidth - r.width - 8) + "px";
  t.style.top = (y + 18 + r.height > innerHeight ? y - r.height - 10 : y + 18) + "px";
}
export function hideTip(){ $("tip").style.display = "none"; }

function keyFromEl(el){
  if (!el) return null;
  if (el.dataset.k) return el.dataset.k;
  if (el.dataset.r) return el.dataset.r;
  return null;
}

/** 마우스 오버: 원문·UEB·지면 어디서든 */
export function onOver(ev){
  const el = ev.target.closest("[data-k],[data-r]");
  if (!el){ return; }
  const key = keyFromEl(el);
  const info = highlight(key, el.closest("#sheet") !== null);
  showTip(info.html, ev.clientX, ev.clientY);
}

/** 키보드(Tab)로 원문 낱말에 갔을 때 */
export function onFocus(ev){
  const el = ev.target.closest("[data-k]");
  if (!el) return;
  const info = highlight(el.dataset.k, false);
  const r = el.getBoundingClientRect();
  showTip(info.html, r.left, r.bottom);
}
