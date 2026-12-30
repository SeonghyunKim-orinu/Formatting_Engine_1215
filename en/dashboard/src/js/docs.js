// 문서 고르기: 골든 정답 · 원고 · 동화책 · 텍스트. 고른 문서와 쪽은 브라우저에 기억한다.
import {S, store} from "./state.js";
import {$, pct} from "./format.js";
import {buildIndex, renderLeft} from "./source.js";
import {buildMaps} from "./mapping.js";
import {clearHL, hideTip} from "./highlight.js";
import {pageCount, setPage} from "./sheet.js";
import {renderVerify} from "./verify.js";

export function initDocs(){
  const DATA = S.data;
  const sel = $("docSel");
  const groups = {golden:"골든 정답", manuscript:"원고", book:"동화책", text:"텍스트"};
  for (const [kind, label] of Object.entries(groups)){
    const og = document.createElement("optgroup"); og.label = label;
    DATA.docs.forEach((d, i) => { if (d.meta.kind === kind){ const o = document.createElement("option"); o.value = i; o.textContent = d.meta.name; og.appendChild(o); } });
    if (og.children.length) sel.appendChild(og);
  }
  sel.addEventListener("change", () => openDoc(+sel.value, 0));
  const savedName = store.get("docName");
  let start = DATA.docs.findIndex(d => d.meta.name === savedName);
  if (start < 0) start = DATA.docs.findIndex(d => d.meta.kind === "manuscript");
  if (start < 0) start = 0;
  if (!DATA.docs.length){ $("src").innerHTML = '<p class="empty">문서가 없습니다.</p>'; return; }
  openDoc(start, start === DATA.docs.findIndex(d => d.meta.name === savedName) ? (+store.get("page") || 0) : 0);
}

export function openDoc(i, p){
  const D = S.D = S.data.docs[i];
  S.current = null; clearHL(); hideTip();          // 앞 문서의 강조 열쇠는 이 문서에 없다
  $("docSel").value = i;
  store.set("docName", D.meta.name);
  const m = D.meta;
  const tv = m.translator_version ? (m.translator_version.version ? " " + m.translator_version.version : "") : "";
  $("metaInfo").textContent = `${m.translator}${tv} · 커밋 ${m.commit} · ${m.cells}칸×${m.lines}줄 · 만든 시각 ${m.created}`;
  const cov = $("coverage");
  const scope = D.coverage_scope ? `(${D.coverage_scope})` : "";
  cov.textContent = `대응률${scope} ` + (D.coverage_note ? `– ${D.coverage_note}`
    : (D.coverage == null && D.golden ? "– 예시 블록 없음" : pct(D.coverage)) +
      (D.fallback && D.fallback.length ? ` · 블록 단위 ${D.fallback.length}` : ""));
  cov.title = D.coverage_note
    ? "예시 점자 묶음 수와 사전 열쇠 낱말 수가 달라 블록 단위로 대응합니다(골든의 영어는 예시에 없는 열쇠, golden_review.md:59). 엔진 문제가 아닙니다."
    : D.golden ? "골든: 시험 장치(앞 채움·비교하지 않는 블록)를 뺀 예시 블록에서, 낱말로 대응된 점자 칸 / 점자 칸"
               : "낱말 단위로 대응된 점자 칸 / 엔진 요소를 뺀 점자 칸";
  $("uebTitle").innerHTML = D.golden
    ? '정답 사전 점자 <small>BANA 예시에서 옮긴 점자 — ueb 점역이 아님 (서식 전)</small>'
    : 'UEB 점역 <small>번역기가 준 블록별 점자 (서식 전)</small>';
  cov.className = "pill" + (!D.coverage_note && D.coverage != null && D.coverage < 0.95 ? " warn" : "");
  buildIndex();
  S.maps = buildMaps(D);
  renderLeft();
  S.markAt = null; S.goldView = "engine";
  $("goldSeg").hidden = !D.golden;
  $("gEngine").setAttribute("aria-pressed", "true"); $("gAnswer").setAttribute("aria-pressed", "false");
  setPage(Math.min(p, Math.max(pageCount() - 1, 0)));
  renderVerify();
}
