// 대응 강조와 말풍선: 원문 · UEB · 지면에서 같은 낱말 · 문장 · 블록 · 점자 줄을 함께 칠한다.
//   낱말(진한 노랑) + 같은 문장(하늘색, R1) · 점자 줄 → 그 줄의 원문(초록, R2) · 블록 이름표 → 블록 전체(R3)
// 강조 열쇠(S.current): 낱말·요소 열쇠("w…" "u…" "f…" "e…"), 점자 줄 "L{p},{l}", 블록 "B{n}"
import {S} from "./state.js";
import {$, KIND_NAMES, cellsText, esc, show} from "./format.js";
import {keyOfRef} from "./source.js";
import {blockKeys, cellsOfKey, lineMembers, linesOf, linesText, sentenceKeys} from "./mapping.js";

const HL = ["on", "blkon", "sent", "lineon", "lnsent", "lnon"];

export function clearHL(){
  document.querySelectorAll(HL.map(c => "." + c).join(",")).forEach(el => el.classList.remove(...HL));
  $("jump").classList.remove("show");
}

/** 원문·UEB에서 열쇠의 요소들 */
function srcEls(key){ return [...(S.index.src.get(key) || []), ...(S.index.ueb.get(key) || [])]; }

/** 지면(지금 쪽)의 칸에 class를 칠하고, 칠한 칸이 있었는지 */
function paintCells(cells, cls){
  const want = new Set(cells.map(([p, l, c]) => `${p},${l},${c}`));
  let hit = false;
  document.querySelectorAll("#sheet .c").forEach(el => { if (want.has(el.dataset.p)){ el.classList.add(cls); hit = true; } });
  return hit;
}

/** 지면(지금 쪽)의 줄 번호에 class */
function paintLines(lines, cls){
  const want = new Set(lines.filter(([p]) => p === S.page + 1).map(([, l]) => String(l)));
  document.querySelectorAll("#sheet .ln[data-ln]").forEach(el => { if (want.has(el.dataset.ln)) el.classList.add(cls); });
}

/** 지금 쪽에 없으면 「n쪽 → 이동」 */
function showJump(what, cells, always){
  const pages = [...new Set(cells.map(([p]) => p))].sort((a, b) => a - b).filter(p => always || p !== S.page + 1);
  if (!pages.length) return;
  const j = $("jump");
  j.innerHTML = `${what} ${pages.map(p => `<a data-go="${p}">${p}쪽 → 이동</a>`).join(" · ")}`;
  j.classList.add("show");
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

/** 낱말·요소 강조 + 같은 문장(R1)과 그 문장의 점자 줄(R3) */
export function highlight(key, scroll){
  const D = S.D;
  clearHL();
  S.current = key;
  const isUnit = key[0] === "u" || key[0] === "f";
  const linkKey = key[0] === "e" ? keyOfRef(key) : key;
  for (const el of srcEls(linkKey)){ el.classList.add("uf".includes(linkKey[0]) ? "blkon" : "on"); if (scroll) el.scrollIntoView({block:"nearest"}); }
  // 우측: 같은 낱말의 칸 (나눈 꼴 조각, 줄 끝 ⠤ 포함). 낱말에 붙지 않은 엔진 요소는 그 요소 칸만
  const info = wordInfo(linkKey[0] === "e" ? key : linkKey);
  const cells = linkKey[0] === "e" ? [] : cellsOfKey(D, linkKey);
  if (key[0] === "e") cells.push(...D.elements[+key.slice(1)].cells);
  const onPage = paintCells(cells, isUnit ? "blkon" : "on");
  // 같은 문장(R1): 낱말 밖의 나머지 낱말과 칸을 하늘색
  const sent = linkKey[0] === "w" ? sentenceKeys(D, S.maps, linkKey) : [];
  const sentCells = sent.flatMap(k => cellsOfKey(D, k));
  for (const k of sent) if (k !== linkKey) srcEls(k).forEach(el => el.classList.add("sent"));
  const own = new Set(cells.map(([p, l, c]) => `${p},${l},${c}`));
  paintCells(sentCells.filter(([p, l, c]) => !own.has(`${p},${l},${c}`)), "sent");
  if (sent.length){
    const lines = linesOf(sentCells);
    paintLines(lines, "lnsent");
    const w = D.units[+linkKey.slice(1).split(".")[0]].words[+linkKey.split(".")[1]];
    info.html += `<br><span class="tipsent">문장 ${w.s + 1} (${sent.length}낱말) → 점자 ${esc(linesText(lines))}</span>`;
  }
  if (!onPage && cells.length) showJump(key[0] === "e" ? "이 요소는" : isUnit ? "이 블록은" : "이 낱말은", cells, true);
  else if (sent.length) showJump("이 문장은 다른 쪽에도:", sentCells, false);
  return info;
}

/** R2 점자 줄 → 그 줄의 원문 낱말·UEB 점자(초록)와 말풍선 */
export function highlightLine(p, l){
  const D = S.D;
  clearHL();
  S.current = `L${p},${l}`;
  const {keys, elements} = lineMembers(D, S.maps, p, l);
  document.querySelectorAll(`#sheet .c`).forEach(el => { if (el.dataset.p.startsWith(`${p},${l},`)) el.classList.add("lineon"); });
  paintLines([[p, l]], "lnon");
  let first = true;
  for (const k of keys) for (const el of srcEls(k)){
    el.classList.add("lineon");
    if (first){ el.scrollIntoView({block:"nearest"}); first = false; }
  }
  for (const k of keys){ const ue = S.index.ueb.get(k); if (ue && ue[0]){ ue[0].scrollIntoView({block:"nearest"}); break; } }
  const parts = [];
  const byBlock = new Map();                      // 블록마다 낱말 묶음
  for (const k of keys){
    const uid = +k.slice(1).split(".")[0], u = D.units[uid];
    if (!byBlock.has(u.node)) byBlock.set(u.node, []);
    byBlock.get(u.node).push(k);
  }
  for (const [n, ks] of byBlock){
    const u = D.units[D.nodes[n].units[0]];
    const words = ks.filter(k => k[0] === "w").map(k => { const [uid, j] = k.slice(1).split(".").map(Number); return D.units[uid].words[j]; });
    const head = `블록 ${n}(${esc(KIND_NAMES[u.kind] || D.nodes[n].label)})`;
    if (!words.length){ parts.push(`${head}: ${ks.some(k => k[0] === "f") ? "시험 장치" : "블록 단위(낱말 대응 없음)"}`); continue; }
    const ss = [...new Set(words.map(w => w.s + 1))];
    const text = words.length > 6 ? `${words.slice(0, 3).map(w => w.t).join(" ")} … ${words.slice(-2).map(w => w.t).join(" ")}` : words.map(w => w.t).join(" ");
    parts.push(`${head} · 문장 ${ss.length > 1 ? `${ss[0]}~${ss[ss.length - 1]}` : ss[0]}: <code>${esc(text)}</code>`);
  }
  if (elements.length) parts.push(`엔진 요소: ${esc([...new Set(elements.map(e => e.desc))].join(", "))}`);
  const html = `<b>점자 ${p}쪽 ${l}줄</b> ↔ ` + (parts.length ? parts.join("<br>") : "빈 줄");
  return {html};
}

/** R3 블록 이름표 → 블록 전체와 그 점자 줄 */
export function highlightBlock(n){
  const D = S.D;
  clearHL();
  S.current = `B${n}`;
  const keys = blockKeys(D, n);
  for (const k of keys) srcEls(k).forEach(el => el.classList.add("blkon"));
  const cells = keys.flatMap(k => cellsOfKey(D, k));
  const lines = linesOf(cells);
  const onPage = paintCells(cells, "blkon");
  paintLines(lines, "lnon");
  if (!onPage && cells.length) showJump("이 블록은", cells, true);
  const node = D.nodes[n];
  return {html: `<b>블록 ${n} ${esc(node.label)}</b> → 점자 ${esc(linesText(lines))}`};
}

/** 쪽을 넘긴 뒤 같은 강조를 다시 */
export function rehighlight(key){
  if (!key) return;
  if (key[0] === "L"){ const [p, l] = key.slice(1).split(",").map(Number); return highlightLine(p, l); }
  if (key[0] === "B") return highlightBlock(+key.slice(1));
  return highlight(key, false);
}

export function showTip(html, x, y){
  const t = $("tip"); t.innerHTML = html; t.style.display = "block";
  const r = t.getBoundingClientRect();
  t.style.left = Math.min(x + 14, innerWidth - r.width - 8) + "px";
  t.style.top = (y + 18 + r.height > innerHeight ? y - r.height - 10 : y + 18) + "px";
}
export function hideTip(){ $("tip").style.display = "none"; }

/** 요소 → 할 강조 (줄 번호 · 블록 이름표 · 낱말/칸) */
function act(el, scroll){
  if (el.dataset.ln) return highlightLine(S.page + 1, +el.dataset.ln);
  if (el.dataset.n) return highlightBlock(+el.dataset.n);
  const key = el.dataset.k || el.dataset.r;
  return key ? highlight(key, scroll) : null;
}
const TARGET = "[data-ln],[data-n],[data-k],[data-r]";

/** 마우스 오버: 원문·UEB·지면 어디서든 */
export function onOver(ev){
  const el = ev.target.closest(TARGET);
  if (!el) return;
  const info = act(el, el.closest("#sheet") !== null && !el.dataset.ln);
  if (info) showTip(info.html, ev.clientX, ev.clientY);
}

/** 키보드(Tab)로 원문 낱말·줄 번호에 갔을 때 */
export function onFocus(ev){
  const el = ev.target.closest(TARGET);
  if (!el) return;
  const info = act(el, false);
  if (!info) return;
  const r = el.getBoundingClientRect();
  showTip(info.html, r.left, r.bottom);
}
