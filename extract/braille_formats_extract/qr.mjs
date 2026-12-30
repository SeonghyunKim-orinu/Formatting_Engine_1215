// 그림 파일의 QR 값을 읽는다: node qr.mjs <kordoc 실행 파일> <그림 파일 폴더> <그림 수>
// 폴더의 파일 이름은 0 부터 차례 번호. 표준 출력 JSON: 그림마다 값 목록, 그림을 풀지 못하면 null.
// zxing-wasm 은 kordoc 과 같은 node_modules 에서 찾는다.
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";

const [kordoc, dir, n] = process.argv.slice(2);
const require = createRequire(kordoc);
const zx = require("zxing-wasm/reader");
const wasm = await readFile(require.resolve("zxing-wasm/reader/zxing_reader.wasm"));
await zx.prepareZXingModule({ overrides: { wasmBinary: new Uint8Array(wasm).buffer }, fireImmediately: true });
const out = [];
for (let i = 0; i < Number(n); i++) {
  const got = await zx.readBarcodes(new Uint8Array(await readFile(`${dir}/${i}`)), { formats: ["QRCode"] }).catch(() => null);
  // 풀지 못한 그림은 예외가 아니라 error 만 든 결과로 온다
  out.push(!got || got.some((r) => r.error) ? null : [...new Set(got.filter((r) => r.isValid && r.text).map((r) => r.text))]);
}
console.log(JSON.stringify(out));
