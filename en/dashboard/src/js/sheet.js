// 우측: 서식 엔진 결과 쪽(칸 눈금이 있는 지면), 쪽 넘기기, 골든 엔진/정답 보기.
import {S, store} from "./state.js";
import {$, BLANK, TAG_CLASS, cellChar, div, show} from "./format.js";
import {rehighlight} from "./highlight.js";
import {renderVerify} from "./verify.js";

/** 결과 쪽 수 — 골든은 정답 줄이 있는 쪽까지 */
export function pageCount(){
  const D = S.D;
  const g = D.golden && D.golden.rows ? Math.max(0, ...D.golden.rows.map(r => r.page)) : 0;
  return Math.max(D.pages.length, g);
}

export function setPage(p){
  S.page = p;
  const total = pageCount();
  $("pageTotal").textContent = total || 0;
  $("pageInput").value = total ? p + 1 : 0;
  $("pageInput").max = total;
  $("prev").disabled = p <= 0; $("next").disabled = p >= total - 1;
  store.set("page", p);
  renderSheet();
  rehighlight(S.current);
  if (S.tab === "judge") renderVerify();
}

export function renderSheet(){
  const D = S.D, page = S.page;
  const sheet = $("sheet");
  sheet.innerHTML = "";
  const cols = D.meta.cells;
  sheet.style.setProperty("--cols", cols);
  if (!pageCount()){ sheet.innerHTML = '<p class="empty">결과 쪽이 없습니다 (engine_errors 확인).</p>'; $("pageInfo").textContent = ""; return; }
  const pg = D.pages[page] || {lines: [], tags: []}, refs = D.cells[page] || [];
  // 골든 대조: 이 쪽의 정답 줄 (파이썬 golden_compare가 계산한 것을 그대로 씀)
  const gRows = D.golden && D.golden.rows ? D.golden.rows.filter(r => r.page === page + 1) : [];
  const gByLine = new Map(gRows.map(r => [r.line, r]));
  const diffSet = new Set(gRows.flatMap(r => r.missing ? [] : r.diff.map(c => r.line + "," + c)));
  const answer = D.golden && S.goldView === "answer";
  const markAt = S.markAt;
  const pp = D.elements.find(e => e.kind === "print_page" && e.cells[0][0] === page + 1);
  $("pageInfo").textContent = `점자 ${page + 1}쪽` + (pp ? ` · 원본 쪽 번호 ${show(pp.braille)}` : "") +
    (D.golden ? ` · 정답 줄 ${D.golden.rows.filter(r => r.page === page + 1).length}개` + (S.goldView === "answer" ? " (정답 보기)" : "") : "");
  const frag = document.createDocumentFragment();
  frag.appendChild(div("ruler", ""));
  for (let c = 1; c <= cols; c++) frag.appendChild(div("ruler", c % 5 === 0 || c === 1 ? c : "·"));
  frag.appendChild(div("ruler", ""));
  for (let l = 0; l < D.meta.lines; l++){
    const line = pg.lines[l] || "", tag = pg.tags[l] || "";
    let cls = TAG_CLASS(tag);
    const gr = gByLine.get(l + 1);
    const lnEl = div("ln", l + 1);
    lnEl.dataset.ln = l + 1; lnEl.tabIndex = 0;          // 줄 번호 → 그 줄의 원문 (R2)
    if (markAt && markAt.page === page + 1 && markAt.line === l + 1) lnEl.classList.add("mark");
    if (gr) lnEl.classList.add("cmp");
    lnEl.title = `점자 ${page + 1}쪽 ${l + 1}줄 — 커서를 올리면 이 줄의 원문`;
    if (gr) lnEl.title = gr.same ? "정답과 같음" : (gr.missing ? "정답 줄이 결과에 없음" : "정답과 다름") + (gr.skip ? " (알려진 차이)" : "");
    frag.appendChild(lnEl);
    const r = refs[l] || [];
    for (let c = 0; c < cols; c++){
      let ch = line[c];
      let dim = false;
      if (answer){                                        // 정답 보기: 비교하는 칸만 정답 글, 나머지는 흐리게
        if (gr && c + 1 >= gr.start && c + 1 <= gr.end){
          const k = c + 1 - gr.start;
          ch = k < gr.expected.length ? gr.expected[k] : BLANK;
        } else dim = true;
      }
      const cell = div("c " + cls, cellChar(ch));
      if (dim) cell.classList.add("dim");
      else if (D.golden && !answer && !(gr && c + 1 >= gr.start && c + 1 <= gr.end)) cell.classList.add("outside");
      if (diffSet.has(`${l + 1},${c + 1}`)) cell.classList.add("diff");
      if (markAt && markAt.page === page + 1 && markAt.line === l + 1){
        cell.classList.add(markAt.col ? (markAt.col === c + 1 ? "mark" : "markrow") : "markrow");
      }
      const ref = r[c];
      if (ref){
        cell.dataset.r = ref;
        cell.classList.add("ref");
        if (ref[0] === "f") cell.classList.add("fix");
        if (ref[0] === "e"){
          cell.classList.add("eng");
          const e = D.elements[+ref.slice(1)];
          if (e && (e.kind === "braille_page" || e.kind === "print_page")) cell.classList.replace(cls, "t-number");
        }
      }
      cell.dataset.p = `${page + 1},${l + 1},${c + 1}`;
      frag.appendChild(cell);
    }
    const band = div("band " + cls, ""); band.title = tag ? "줄 종류: " + tag : "빈 줄";
    frag.appendChild(band);
  }
  sheet.appendChild(frag);
}

/** 골든: 엔진 결과 | 정답 지면 */
export function setGold(v){
  S.goldView = v;
  $("gEngine").setAttribute("aria-pressed", v === "engine"); $("gAnswer").setAttribute("aria-pressed", v === "answer");
  renderSheet(); rehighlight(S.current);
}
