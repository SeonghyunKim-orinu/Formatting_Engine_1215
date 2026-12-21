// 확인 대시보드 Vite 설정 (12-21). 화면 골격 index.html, 디자인 src/styles/, 동작 src/js/.
// 데이터 public/data.json은 파이썬이 만든다(npm run data) — 커밋하지 않는다.
import {defineConfig} from "vite";

export default defineConfig({
  base: "./",                       // dist/를 어느 경로에 두어도 열리게
  server: {port: 5500, strictPort: true, host: "127.0.0.1"},
  preview: {port: 5500, strictPort: true, host: "127.0.0.1"},
  build: {outDir: "dist", emptyOutDir: true},
});
