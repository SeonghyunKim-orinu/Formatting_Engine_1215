// 이벤트 연결: 보기 바꾸기, 쪽 넘기기, 키보드, 마우스 오버, 좌측 경계 끌기. 시작할 때 한 번 부른다.
import {S, store} from "./state.js";
import {$, LEGEND} from "./format.js";
import {renderLeft} from "./source.js";
import {pageCount, renderSheet, setGold, setPage} from "./sheet.js";
import {clearHL, hideTip, onFocus, onOver, rehighlight, showTip} from "./highlight.js";
import {onVerifyClick} from "./verify.js";

/** 유니코드 | BRF 보기 */
export function setView(v){
  S.view = v; store.set("view", v);
  document.body.classList.toggle("brf", v === "brf");
  $("vUni").setAttribute("aria-pressed", v === "uni"); $("vBrf").setAttribute("aria-pressed", v === "brf");
  if (S.D){ renderLeft(); renderSheet(); S.current = null; }
}

function bindResizer(){
  const left = $("left"), rz = $("resizer");
  let drag = false;
  const saved = store.get("split"); if (saved) left.style.setProperty("--top", saved);
  rz.addEventListener("mousedown", e => { drag = true; e.preventDefault(); });
  addEventListener("mouseup", () => drag = false);
  addEventListener("mousemove", e => {
    if (!drag) return;
    const r = left.getBoundingClientRect();
    const pctTop = Math.max(15, Math.min(85, (e.clientY - r.top) / r.height * 100)).toFixed(1) + "%";
    left.style.setProperty("--top", pctTop); store.set("split", pctTop);
  });
  rz.addEventListener("keydown", e => {
    const cur = parseFloat(getComputedStyle(left).getPropertyValue("--top")) || 55;
    const d = e.key === "ArrowUp" ? -5 : e.key === "ArrowDown" ? 5 : 0;
    if (d){ const v = Math.max(15, Math.min(85, cur + d)) + "%"; left.style.setProperty("--top", v); store.set("split", v); e.preventDefault(); e.stopPropagation(); }
  });
}

export function bindEvents(){
  $("verifyBody").addEventListener("click", onVerifyClick);
  $("gEngine").onclick = () => setGold("engine");
  $("gAnswer").onclick = () => setGold("answer");
  $("vUni").onclick = () => setView("uni");
  $("vBrf").onclick = () => setView("brf");
  $("prev").onclick = () => S.page > 0 && setPage(S.page - 1);
  $("next").onclick = () => S.D && S.page < pageCount() - 1 && setPage(S.page + 1);
  $("pageInput").addEventListener("change", e => { const v = Math.max(1, Math.min(pageCount(), +e.target.value || 1)); setPage(v - 1); });
  $("jump").addEventListener("click", e => { const a = e.target.closest("[data-go]"); if (a){ const k = S.current; setPage(+a.dataset.go - 1); rehighlight(k); } });
  document.addEventListener("keydown", e => {
    if (e.target instanceof Element && e.target.matches("input,select,textarea")) return;
    if (e.key === "ArrowLeft"){ $("prev").click(); e.preventDefault(); }
    if (e.key === "ArrowRight"){ $("next").click(); e.preventDefault(); }
    if (e.key === "Escape"){ clearHL(); hideTip(); S.current = null; }
  });
  for (const id of ["src", "ueb", "sheet"]){
    $(id).addEventListener("mouseover", onOver);
    $(id).addEventListener("mousemove", e => { if ($("tip").style.display === "block" && e.target.closest("[data-ln],[data-n],[data-k],[data-r]")) showTip($("tip").innerHTML, e.clientX, e.clientY); });
    $(id).addEventListener("mouseleave", hideTip);
  }
  for (const id of ["src", "sheet"]){ $(id).addEventListener("focusin", onFocus); $(id).addEventListener("focusout", hideTip); }
  bindResizer();

  $("legend").innerHTML = LEGEND.map(([c, t]) => `<span style="--sw:var(--c-${c.slice(2)})">${t}</span>`).join("") +
    '<span class="hlkey" style="--sw:var(--hl)">낱말</span><span class="hlkey" style="--sw:var(--sent)">같은 문장</span>' +
    '<span class="hlkey" style="--sw:var(--line)">같은 점자 줄 (줄 번호에 커서)</span><span class="hlkey" style="--sw:var(--hl2)">블록 (이름표에 커서)</span>';
  document.body.classList.toggle("brf", S.view === "brf");
  $("vUni").setAttribute("aria-pressed", S.view === "uni"); $("vBrf").setAttribute("aria-pressed", S.view === "brf");
}
