// DOM 도우미와 글 만들기(점자 보기 바꾸기, 칸 목록 → 글). 화면 상태는 읽기만 한다.
import {S} from "./state.js";

export const BLANK = "⠀";

export const KIND_NAMES = {
  para_indented:"들여쓴 단락", para_blocked:"블록 단락", list_item:"목록 항목", footnote:"각주",
  heading_center:"가운데 제목", heading_cell5:"cell-5 제목", heading_cell7:"cell-7 제목",
  context_break:"문맥 전환", termination:"종결선"
};

/** 줄 종류(엔진 tags) → 색 이름 */
export const TAG_CLASS = t => {
  if (!t) return "t-blank";
  if (t.startsWith("heading") || t === "center") return "t-heading";
  if (t.startsWith("para")) return "t-para";
  if (t === "list_item") return "t-list";
  if (t === "footnote") return "t-footnote";
  if (t === "separator") return "t-sep";
  if (t === "indicator") return "t-indicator";
  if (t === "end_statement") return "t-end";
  if (t === "title" || t === "running_head") return "t-title";
  if (t === "blank") return "t-blank";
  return "t-para";
};

export const LEGEND = [["t-heading","제목"],["t-para","단락"],["t-list","목록"],["t-footnote","각주"],["t-sep","각주 구분선"],
  ["t-indicator","쪽 바뀜 표시"],["t-title","서명 줄·running head"],["t-number","쪽 번호"],["t-end","권 끝 문구"],["t-blank","빈 줄"]];

export const $ = id => document.getElementById(id);
export function div(cls, text){ const d = document.createElement("div"); d.className = cls; d.textContent = text; return d; }
export function span(cls, text, key){ const s = document.createElement("span"); s.className = cls; s.textContent = text; s.dataset.k = key; return s; }
export function esc(s){ return String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c])); }
export function pct(x){ return x == null ? "–" : (x * 100).toFixed(1) + "%"; }

/** 유니코드 점자 → 지금 보기(유니코드 | BRF) */
export function show(s){ return S.view === "brf" ? [...s].map(ch => S.data.brf[ch] ?? ch).join("") : s; }
export function cellChar(ch){ if (ch === BLANK || ch === undefined) return ""; return S.view === "brf" ? (S.data.brf[ch] ?? ch) : ch; }

/** [[p,l,c]…] → "1쪽 4줄 6~10칸, 5줄 1~3칸" */
export function cellsText(cells){
  if (!cells || !cells.length) return "결과에 없음";
  const groups = [];
  for (const [p,l,c] of cells){
    const g = groups[groups.length - 1];
    if (g && g.p === p && g.l === l && c === g.b + 1) g.b = c; else groups.push({p, l, a:c, b:c});
  }
  let lastP = null;
  return groups.map(g => { const s = (g.p !== lastP ? g.p + "쪽 " : "") + g.l + "줄 " + (g.a === g.b ? g.a : g.a + "~" + g.b) + "칸"; lastP = g.p; return s; }).join(", ");
}

export function today(){ const d = new Date(); return `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`; }
