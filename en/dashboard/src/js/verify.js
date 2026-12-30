// 검증 패널(2단계): 파이썬이 계산한 검사·골든 대조를 보이고, 사람 판정을 받는다. 페이지는 다시 계산하지 않는다.
import {S, store} from "./state.js";
import {$, esc, show, today} from "./format.js";
import {pageCount, setPage} from "./sheet.js";
import {VERDICTS, exportQuestions, exportReview, reviews, saveReviews, scopeKey} from "./review.js";

const KIND_LABEL = {findings:"findings", asks:"asks", lint:"lint", preserve:"점자 보존", engine_errors:"engine_errors", golden:"골든 대조", same:"같음"};

function locText(at){ if (!at || !at.page) return "자리 없음"; return `${at.page}쪽` + (at.line ? ` ${at.line}줄` : "") + (at.col ? ` ${at.col}칸` : "") + (at.approx ? " (대략)" : ""); }

/** 검사 항목의 자리로 가서 줄(밑줄)·칸(빨간 테두리) 표시 */
function goTo(at){
  if (!at || !at.page) return;
  S.markAt = at;
  setPage(Math.min(at.page, pageCount()) - 1);
  const el = document.querySelector(`#sheet .c.mark, #sheet .c.markrow`);
  if (el) el.scrollIntoView({block:"nearest"});
}

export function renderVerify(){
  const D = S.D, c = D.checks, items = c.checks || [];
  $("verifySum").textContent = `검증 — lint ${c.lint.length} · 보존 ${c.preserve_ok ? "통과" : "실패"} · findings ${c.findings.length} · asks ${c.asks.length}` +
    (D.golden ? ` · 골든 다른 줄 ${D.golden.rows.filter(r => !r.same).length}/${D.golden.rows.length}` : "") +
    (Object.keys(reviews).length ? ` · 판정 ${Object.keys(reviews).length}` : "");
  const body = $("verifyBody");
  const tabs = [["checks", `검사 결과 (${items.length})`]].concat(D.golden ? [["golden", "골든 대조"]] : []).concat([["judge", "판정"]]);
  if (!tabs.some(t => t[0] === S.tab)) S.tab = "checks";
  body.innerHTML = `<div class="tabs" role="tablist">${tabs.map(([k, t]) => `<button role="tab" data-tab="${k}" aria-selected="${k === S.tab}">${t}</button>`).join("")}</div><div id="tabBody"></div>`;
  const tb = $("tabBody");
  if (S.tab === "checks") renderChecks(tb, items);
  else if (S.tab === "golden") renderGolden(tb);
  else renderJudge(tb);
}

/** 탭·칩 누르기 (verifyBody에 한 번 건다) */
export function onVerifyClick(e){
  const t = e.target.closest("[data-tab]"); if (t){ S.tab = t.dataset.tab; store.set("tab", S.tab); renderVerify(); return; }
  const c = e.target.closest("[data-chip]"); if (c){ S.chip = c.dataset.chip; renderVerify(); }
}

function itemLi(kind, text, at, extra){
  const li = document.createElement("li");
  li.innerHTML = `<span class="k ${kind}">${esc(KIND_LABEL[kind] || kind)}</span><span>${esc(text)}${extra || ""}</span><span class="loc">${esc(locText(at))}</span>`;
  if (at && at.page){
    li.className = "go"; li.tabIndex = 0;
    const go = () => { document.querySelectorAll(".items li.sel").forEach(x => x.classList.remove("sel")); li.classList.add("sel"); goTo(at); };
    li.onclick = go; li.onkeydown = e => { if (e.key === "Enter" || e.key === " "){ go(); e.preventDefault(); } };
  }
  return li;
}

function renderChecks(tb, items){
  const kinds = ["all", ...new Set(items.map(x => x.kind))];
  if (!kinds.includes(S.chip)) S.chip = "all";
  const chip = S.chip;
  tb.innerHTML = `<div class="chips">${kinds.map(k => `<button data-chip="${k}" aria-pressed="${k === chip}">${k === "all" ? "전체" : esc(KIND_LABEL[k] || k)} ${k === "all" ? items.length : items.filter(x => x.kind === k).length}</button>`).join("")}</div>`;
  if (!items.length){ tb.insertAdjacentHTML("beforeend", '<p class="note">검사 결과가 없습니다 — lint 0, 점자 보존 통과, 알림 없음.</p>'); return; }
  const ul = document.createElement("ul"); ul.className = "items";
  items.filter(x => chip === "all" || x.kind === chip).forEach(x => ul.appendChild(itemLi(x.kind, x.text, x.at, x.known ? ' <span class="note">(알려진 차이)</span>' : "")));
  tb.appendChild(ul);
  tb.insertAdjacentHTML("beforeend", '<p class="note">누르면 그 쪽으로 가서 줄(아래 밑줄)과 칸(빨간 테두리)을 표시합니다. 「대략」은 배치하지 않은 블록(표 등) 뒤 첫 블록 자리입니다. 검사는 파이썬 엔진이 계산한 결과이고, 페이지는 다시 계산하지 않습니다.</p>');
}

function renderGolden(tb){
  const g = S.D.golden, bad = g.rows.filter(r => !r.same);
  tb.innerHTML = `<p><b>${esc(g.source)}</b> · <code>${esc(g.file)}</code> · PDF ${esc(g.pdf_page || "?")}쪽 · ` +
    `${g.verified ? "작성자 대조됨" : "<b>작성자 대조 전</b>(verified = false)"} · 비교하는 줄 ${g.rows.length}개 중 다른 줄 ${bad.length}개</p>` +
    `<p class="note">우측 위 「정답」을 누르면 정답 지면(비교하지 않는 칸은 흐리게)을 봅니다. 다른 칸은 두 보기 모두 빨갛게 칠합니다. 비교 방법은 골든 시험(tests/test_golden.py)과 같고 같은지 시험합니다(tests/unit/test_dashboard_data.py).</p>`;
  const ul = document.createElement("ul"); ul.className = "items";
  for (const r of g.rows){
    const text = r.same ? "같음" : r.missing ? "결과에 없는 줄" : `다른 칸 ${r.diff.length}개 (${r.diff.join(", ")}칸)`;
    const extra = ` · 정답 <code>${esc(r.brf || show(r.expected))}</code>` + (r.skip ? ` <span class="note">알려진 차이: ${esc(r.skip)}</span>` : "");
    ul.appendChild(itemLi(r.same ? "same" : "golden", `쪽 ${r.page} 줄 ${r.line}: ${text}`, {page: r.page, line: r.line, col: r.diff[0]}, extra));
  }
  tb.appendChild(ul);
}

function renderJudge(tb){
  const D = S.D;
  const key = scopeKey(), cur = reviews[key] || {verdict: "", memo: ""};
  const scope = D.golden ? `예시 전체 (${esc(D.golden.source)})` : `점자 ${S.page + 1}쪽`;
  tb.innerHTML = `<div class="judge">
    <div><b>${esc(D.meta.name)}</b> · ${scope}</div>
    <div class="opts" role="radiogroup" aria-label="판정">${VERDICTS.map(([v, t]) => `<label><input type="radio" name="verdict" value="${v}" ${cur.verdict === v ? "checked" : ""}> ${t}</label>`).join("")}</div>
    <textarea id="memo" placeholder="메모 — 틀림이면 어디가 어떻게, 질문이면 점역 전문가에게 물을 내용">${esc(cur.memo || "")}</textarea>
    <div class="row">
      <button id="expJson">review_${today()}.json 내보내기</button>
      <button id="expQ">질문 목록(.md) 내보내기</button>
      <button id="clearDoc">이 문서 판정 지우기</button>
      <span class="note">판정 ${Object.keys(reviews).length}개 저장됨(이 브라우저)</span>
    </div>
    <p class="note">판정은 이 브라우저에만 저장됩니다. 내보낸 파일은 골든 정답을 바꾸지 않습니다 — <code>verified</code>는 사람이 이 파일을 보고 정답 파일에서 직접 바꿉니다. ${D.golden ? "골든은 예시마다 하나를 판정합니다." : "쪽을 넘기면 그 쪽의 판정으로 바뀝니다."}</p>
  </div>`;
  const save = () => {
    const v = (tb.querySelector('input[name="verdict"]:checked') || {}).value || "";
    const memo = $("memo").value;
    if (!v && !memo.trim()) delete reviews[key];
    else reviews[key] = {verdict: v, memo, updated: new Date().toISOString(), doc: D.meta.name, page: D.golden ? null : S.page + 1};
    saveReviews();
    $("verifySum").textContent = $("verifySum").textContent.replace(/ · 판정 \d+$/, "") + (Object.keys(reviews).length ? ` · 판정 ${Object.keys(reviews).length}` : "");
  };
  tb.querySelectorAll('input[name="verdict"]').forEach(r => r.onchange = save);
  $("memo").oninput = save;
  $("expJson").onclick = exportReview;
  $("expQ").onclick = exportQuestions;
  $("clearDoc").onclick = () => {
    if (!confirm(`「${D.meta.name}」의 판정을 모두 지울까요?`)) return;
    Object.keys(reviews).forEach(k => { if (k.startsWith(D.meta.name + "::")) delete reviews[k]; });
    saveReviews(); renderVerify();
  };
}
