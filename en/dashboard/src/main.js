// 시작점: 디자인(CSS)을 순서대로 불러오고, data.json을 받아 화면을 그린다.
// data.json은 파이썬이 만든다: npm run data (= en/tools/dashboard_data.py). 화면은 계산하지 않고 보이기만 한다.
import "./styles/base.css";
import "./styles/layout.css";
import "./styles/source.css";
import "./styles/sheet.css";
import "./styles/verify.css";
import "./styles/tooltip.css";

import {S} from "./js/state.js";
import {$, esc} from "./js/format.js";
import {bindEvents} from "./js/events.js";
import {initDocs} from "./js/docs.js";

async function loadData(){
  const res = await fetch(new URL("data.json", document.baseURI), {cache: "no-store"});
  if (!res.ok) throw new Error(`data.json ${res.status}`);
  return res.json();
}

bindEvents();
loadData()
  .then(data => { S.data = data; initDocs(); },
        e => {                                   // 읽기 실패만 여기서 — 그리기 오류는 콘솔에 그대로
          $("src").innerHTML = `<p class="errors">데이터를 읽지 못했습니다 (${esc(e.message)}).<br>` +
            `먼저 <code>npm run data</code>로 <code>public/data.json</code>을 만드세요.</p>`;
        });
