// 좌측: 원문 · UEB 점역(번역기가 준 블록별 점자, 서식 전)과 대응 색인.
import {S} from "./state.js";
import {$, esc, show, span} from "./format.js";

/** 대응 색인: 열쇠 → 원문·UEB 요소 */
export function buildIndex(){
  S.index = {src:new Map(), ueb:new Map()};
}
function addIdx(map, key, el){ if (!map.has(key)) map.set(key, []); map.get(key).push(el); }

/** 지면 칸의 참조(r) → 강조 열쇠. 엔진 요소가 낱말에 붙어 있으면 그 낱말 열쇠 */
export function keyOfRef(r){
  if (!r) return null;
  if (r[0] === "w") return r;                   // "w3.5"
  if (r[0] === "u") return r;                   // "u3"
  if (r[0] === "f") return r;                   // "f3" 골든 시험 장치(앞 채움)
  if (r[0] === "e"){
    const e = S.D.elements[+r.slice(1)];
    return e && e.word ? `w${e.word[0]}.${e.word[1]}` : r;
  }
  return null;
}

export function renderLeft(){
  const D = S.D, index = S.index;
  const src = $("src"), ueb = $("ueb");
  src.innerHTML = ""; ueb.innerHTML = "";
  if (D.checks.engine_errors.length){
    const e = document.createElement("div"); e.className = "errors";
    e.textContent = "engine_errors: " + D.checks.engine_errors.join(" / ");
    src.appendChild(e);
  }
  if (D.golden){
    const g = D.golden, info = document.createElement("div"); info.className = "goldinfo";
    info.innerHTML = `<b>골든 정답 — 예시 조각 대조</b> · ${esc(g.source)} · PDF ${esc(g.pdf_page || "?")}쪽 · ` +
      `${g.verified ? "작성자 대조됨" : "작성자 대조 전"}` +
      (g.ir_note ? `<span class="note">입력 방법(ir_note): ${esc(g.ir_note)}</span>` : "") +
      `<span class="note">BANA 예시는 점자만 있어, 아래 영어는 정답 점자를 찾는 사전 열쇠입니다(원고 원문이 아님). ` +
      `회색 블록은 예시 줄을 PDF와 같은 줄에 두거나 엔진 규칙을 피하려고 넣은 시험 장치입니다. ` +
      `우측 지면은 정답과 비교하는 칸(줄 번호 파란색)만 또렷하고 나머지는 흐립니다.</span>`;
    src.appendChild(info);
  }
  if (D.meta.title){
    const t = document.createElement("div"); t.className = "blk marker";
    t.innerHTML = `<span class="badge">서명</span>${esc(D.meta.title)} <span class="meta">(meta.title — 결과 1쪽 1줄, 엔진 요소로 표시)</span>`;
    src.appendChild(t);
  }
  for (const n of D.nodes){
    const box = document.createElement("div"); box.className = "blk";
    const ub = document.createElement("div"); ub.className = "blk";
    if (!n.units.length){
      box.classList.add("marker"); box.innerHTML = `<span class="badge">${n.i} ${esc(n.label)}</span>${esc(n.desc)}`;
      src.appendChild(box);
      if (n.label === "쪽"){ ub.classList.add("marker"); ub.innerHTML = `<span class="badge">${n.i} 쪽</span>${esc(n.desc)}`; ueb.appendChild(ub); }
      continue;
    }
    const roles = n.units.map(uid => D.units[uid].role || "example");
    const allFix = roles.every(r => r === "filler" || r === "uncompared");
    const label = allFix ? `시험 장치 · ${roles[0] === "filler" ? "앞 채움" : "비교하지 않음"} (IR: ${n.label})` : n.label;
    box.innerHTML = `<span class="badge${allFix ? " fix" : ""}" data-n="${n.i}" title="이 블록 전체와 점자 줄 보기">${n.i} ${esc(label)}</span>`;
    ub.innerHTML = box.innerHTML;
    if (allFix){ box.classList.add("fixture"); ub.classList.add("fixture"); }
    for (const uid of n.units){
      const u = D.units[uid];
      const role = u.role || "example";
      if (role === "filler" || role === "filler+example"){        // 앞 채움: 이름표 + 압축한 x 점자, 뒤 예시는 블록 단위
        const sline = document.createElement("span"); sline.className = "unit";
        const bline = document.createElement("span"); bline.className = "unit braille";
        const lab = (u.text || "").match(/^\[[^\]]*\]/)[0];
        const fs = span("w fixspan", lab, "f" + uid); fs.title = u.role_note; sline.appendChild(fs); addIdx(index.src, "f" + uid, fs);
        const fb2 = span("w fixspan", `${show("⠭⠭⠭")}… (앞 채움 ${u.filler_len}칸)`, "f" + uid); bline.appendChild(fb2); addIdx(index.ueb, "f" + uid, fb2);
        if (role === "filler+example"){
          sline.insertAdjacentHTML("afterbegin", '<span class="badge fix">시험 장치 + 예시</span>');
          sline.appendChild(document.createTextNode(" ")); bline.appendChild(document.createTextNode(" "));
          if (u.mode === "word"){                                  // 예시 부분: 낱말 대응
            u.words.forEach((w, k) => {
              if (k) sline.appendChild(document.createTextNode(" "));
              const s = span("w", w.t, `w${uid}.${k}`); s.tabIndex = 0; sline.appendChild(s); addIdx(index.src, `w${uid}.${k}`, s);
            });
            let pos = u.filler_len;
            u.words.forEach((w, k) => {
              if (w.st > pos) bline.appendChild(document.createTextNode(show(u.braille.slice(pos, w.st))));
              const bb = span("w", show(w.b), `w${uid}.${k}`); bline.appendChild(bb); addIdx(index.ueb, `w${uid}.${k}`, bb);
              pos = w.en;
            });
          } else {                                                 // 낱말 수가 달라 블록 단위
            box.classList.add("fb"); ub.classList.add("fb");
            const rest = (u.text || "").slice(lab.length).trim();
            const s = span("w", rest || "(글 없음)", "u" + uid); sline.appendChild(s); addIdx(index.src, "u" + uid, s);
            const r = document.createElement("span"); r.className = "badge fb"; r.textContent = "블록 단위 · 사전 열쇠"; r.title = u.reason;
            sline.appendChild(document.createTextNode(" ")); sline.appendChild(r);
            const bb = span("w", show(u.braille.slice(u.filler_len)), "u" + uid); bline.appendChild(bb); addIdx(index.ueb, "u" + uid, bb);
          }
        }
        box.appendChild(sline); ub.appendChild(bline);
        continue;
      }
      const fb = u.mode !== "word";
      const sline = document.createElement("span"); sline.className = "unit";
      const bline = document.createElement("span"); bline.className = "unit braille";
      if (n.units.length > 1){
        const tag = u.kind === "footnote" ? `단락 ${u.part + 1}` : `항목 ${u.item + 1}`;
        sline.innerHTML = `<span class="badge">${tag}</span>`; bline.innerHTML = `<span class="badge">${tag}</span>`;
      }
      if (fb){
        box.classList.add("fb"); ub.classList.add("fb");
        const s = span("w", u.text ?? "(엔진이 만든 블록)", "u" + uid); sline.appendChild(s); addIdx(index.src, "u" + uid, s);
        const b = span("w", show(u.braille), "u" + uid); bline.appendChild(b); addIdx(index.ueb, "u" + uid, b);
        const r = document.createElement("span"); r.className = "badge fb"; r.textContent = "블록 단위";
        r.title = u.reason; sline.appendChild(document.createTextNode(" ")); sline.appendChild(r);
      } else {
        u.words.forEach((w, k) => {
          if (k) sline.appendChild(document.createTextNode(" "));
          const s = span("w", w.t, `w${uid}.${k}`); s.tabIndex = 0; sline.appendChild(s); addIdx(index.src, `w${uid}.${k}`, s);
        });
        let pos = 0;
        const lim = role === "example+filler" ? u.filler_from : u.braille.length;
        u.words.forEach((w, k) => {
          if (w.st > pos) bline.appendChild(document.createTextNode(show(u.braille.slice(pos, w.st))));
          const b = span("w", show(w.b), `w${uid}.${k}`); bline.appendChild(b); addIdx(index.ueb, `w${uid}.${k}`, b);
          pos = w.en;
        });
        if (pos < lim) bline.appendChild(document.createTextNode(show(u.braille.slice(pos, lim))));
        if (role === "example+filler"){                            // 예시 뒤 채움: 이름표 + 압축한 x 점자
          const lab = (u.text.match(/\[[^\]]*\]\s*$/) || ["[앞 채움]"])[0].trim();
          const fs = span("w fixspan", lab, "f" + uid); fs.title = u.role_note;
          sline.appendChild(document.createTextNode(" ")); sline.appendChild(fs); addIdx(index.src, "f" + uid, fs);
          sline.insertAdjacentHTML("beforeend", ' <span class="badge fix">시험 장치</span>');
          const fb2 = span("w fixspan", `${show("⠭⠭⠭")}… (뒤 채움 ${u.braille.length - u.filler_from}칸)`, "f" + uid);
          bline.appendChild(document.createTextNode(" ")); bline.appendChild(fb2); addIdx(index.ueb, "f" + uid, fb2);
        }
      }
      box.appendChild(sline); ub.appendChild(bline);
    }
    src.appendChild(box); ueb.appendChild(ub);
  }
}
