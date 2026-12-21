// 사람 판정: 브라우저 저장소에 두고 review_YYYYMMDD.json · questions_YYYYMMDD.md로 내보낸다.
// 내보낸 파일은 골든 정답을 바꾸지 않는다 — verified는 사람이 정답 파일에서 직접 바꾼다.
import {S, store} from "./state.js";
import {today} from "./format.js";

export const VERDICTS = [["ok","맞음"],["wrong","틀림"],["question","질문"]];
export const reviews = (() => { try { return JSON.parse(store.get("reviews") || "{}"); } catch(e){ return {}; } })();
export function saveReviews(){ store.set("reviews", JSON.stringify(reviews)); }

/** 판정 단위: 골든은 예시 하나, 그 밖은 점자 쪽 하나 */
export function scopeKey(){ return S.D.golden ? `${S.D.meta.name}::example` : `${S.D.meta.name}::page${S.page + 1}`; }

function brfLines(doc, p){ const pg = doc.pages[p - 1]; return pg ? pg.lines.map(l => [...l].map(ch => S.data.brf[ch] ?? ch).join("")) : []; }

function reviewRecords(){
  return Object.entries(reviews).map(([key, r]) => {
    const doc = S.data.docs.find(d => d.meta.name === r.doc) || null;
    const rec = {doc: r.doc, scope: key.endsWith("::example") ? "example" : "page", page: r.page, verdict: r.verdict || null,
                 memo: r.memo || "", updated: r.updated};
    if (doc){
      rec.kind = doc.meta.kind; rec.translator = doc.meta.translator; rec.engine_commit = doc.meta.commit; rec.data_created = doc.meta.created;
      if (doc.golden){ rec.golden_file = doc.golden.file; rec.golden_verified = doc.golden.verified; rec.golden_source = doc.golden.source;
                       rec.golden_different_lines = doc.golden.rows.filter(x => !x.same).length; }
      if (r.page) rec.page_brf = brfLines(doc, r.page);
    } else rec.missing_doc = true;                    // 데이터를 다시 만들며 이름이 바뀐 문서
    return rec;
  });
}

function questionsMd(recs){
  const qs = recs.filter(r => r.verdict === "question");
  const lines = [`# 점역 전문가 질문 후보 (확인 대시보드 판정, ${today().replace(/(\d{4})(\d{2})(\d{2})/, "$1-$2-$3")})`, "",
    "> 번호(Q9 …)는 붙이지 않았습니다. `docs/golden_review.md` 「질문」에 옮길 때 작성자가 정합니다.",
    "> 엔진 결과는 아래 기준 커밋의 엔진 기본값입니다. 답을 받기 전까지 엔진은 기본값으로 둡니다.", ""];
  for (const r of qs){
    const where = r.golden_source ? `${r.golden_source}` : `${r.doc} · 점자 ${r.page}쪽`;
    lines.push(`- **Q? (${where})** ${r.memo.trim() || "(메모 없음)"}`);
    lines.push(`  엔진: ${r.translator || "?"}, 기준 커밋 ${r.engine_commit || "?"}` + (r.golden_file ? `, 정답 \`${r.golden_file}\`(${r.golden_verified ? "작성자 대조됨" : "대조 전"}, 다른 줄 ${r.golden_different_lines})` : "") + ".");
    if (r.page_brf){ lines.push("", "  ```text", ...r.page_brf.map((l, i) => `  ${String(i + 1).padStart(2)} ${l}`), "  ```"); }
  }
  if (!qs.length) lines.push("(「질문」으로 판정한 것이 없습니다.)");
  return lines.join("\n") + "\n";
}

function download(name, text, type){
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], {type}));
  a.download = name; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
}

export function exportReview(){
  const recs = reviewRecords();
  const out = {schema: 1, made: new Date().toISOString(),
    note: "확인 대시보드 사람 판정. 이 파일은 골든 정답을 바꾸지 않는다 — verified는 사람이 이 파일을 보고 tests/golden/*.toml에서 직접 바꾼다(엔진·Claude는 바꾸지 않음).",
    counts: Object.fromEntries(VERDICTS.map(([v]) => [v, recs.filter(r => r.verdict === v).length])),
    reviews: recs, questions_md: questionsMd(recs)};
  download(`review_${today()}.json`, JSON.stringify(out, null, 2), "application/json");
}
export function exportQuestions(){ download(`questions_${today()}.md`, questionsMd(reviewRecords()), "text/markdown"); }
