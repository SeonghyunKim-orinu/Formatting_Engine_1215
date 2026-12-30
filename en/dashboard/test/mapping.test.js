// 대응 계산 시험 (node --test, npm test). 작은 손 데이터로: 문장 강조(R1) · 점자 줄 → 산문(R2) · 문장·블록 → 점자 줄(R3).
import test from "node:test";
import assert from "node:assert/strict";
import {blockKeys, buildMaps, cellsOfKey, lineMembers, linesOf, linesText, sentenceKeys} from "../src/js/mapping.js";

// 1쪽: 1줄 원본 쪽 번호, 2줄 "Aa bb-" (bb는 나눈 꼴, 줄 끝 ⠤ 요소), 3줄 "cc. Dd" — 문장 0 = Aa bb cc., 문장 1 = Dd
// 블록 1은 낱말 대응 못 한 블록 단위(u1), 2쪽 1줄
const D = {
  nodes: [{i: 0, units: [0]}, {i: 1, units: [1]}],
  units: [
    {node: 0, mode: "word", words: [
      {t: "Aa", s: 0, cells: [[1, 2, 1], [1, 2, 2]]},
      {t: "bb", s: 0, cells: [[1, 2, 4], [1, 3, 1]]},
      {t: "cc.", s: 0, cells: [[1, 3, 3], [1, 3, 4]]},
      {t: "Dd", s: 1, cells: [[1, 3, 6], [1, 3, 7]]},
    ]},
    {node: 1, mode: "para", words: [], cells: [[2, 1, 1], [2, 1, 2]]},
  ],
  elements: [
    {kind: "print_page", desc: "원본 쪽 번호", cells: [[1, 1, 39], [1, 1, 40]], word: null},
    {kind: "hyphen", desc: "나눈 꼴 ⠤", cells: [[1, 2, 5]], word: [0, 1]},
  ],
  cells: [
    [
      Object.assign(Array(40).fill(null), {38: "e0", 39: "e0"}),
      ["w0.0", "w0.0", null, "w0.1", "e1"],
      ["w0.1", null, "w0.2", "w0.2", null, "w0.3", "w0.3"],
    ],
    [["u1", "u1"]],
  ],
};
const maps = buildMaps(D);

test("R1 같은 문장의 낱말만 모은다", () => {
  assert.deepEqual(sentenceKeys(D, maps, "w0.1"), ["w0.0", "w0.1", "w0.2"]);
  assert.deepEqual(sentenceKeys(D, maps, "w0.3"), ["w0.3"]);
  assert.deepEqual(sentenceKeys(D, maps, "u1"), []);
});

test("R2 점자 줄 → 그 줄의 낱말(원문 차례)과 엔진 요소, 나눈 낱말은 두 줄 모두", () => {
  assert.deepEqual(lineMembers(D, maps, 1, 2).keys, ["w0.0", "w0.1"]);
  assert.deepEqual(lineMembers(D, maps, 1, 3).keys, ["w0.1", "w0.2", "w0.3"]);
  const top = lineMembers(D, maps, 1, 1);
  assert.deepEqual(top.keys, []);
  assert.deepEqual(top.elements.map(e => e.kind), ["print_page"]);
  assert.deepEqual(lineMembers(D, maps, 2, 1).keys, ["u1"]);
  assert.deepEqual(lineMembers(D, maps, 9, 9), {keys: [], elements: []});
});

test("R2 낱말에 붙은 줄 끝 ⠤는 엔진 요소 목록이 아니라 그 낱말로 센다", () => {
  assert.deepEqual(lineMembers(D, maps, 1, 2).elements, []);
});

test("R3 문장 → 점자 줄 범위", () => {
  const cells = sentenceKeys(D, maps, "w0.0").flatMap(k => cellsOfKey(D, k));
  assert.deepEqual(linesOf(cells), [[1, 2], [1, 3]]);
  assert.equal(linesText(linesOf(cells)), "1쪽 2~3줄");
});

test("R3 블록 → 열쇠와 줄", () => {
  assert.deepEqual(blockKeys(D, 0), ["w0.0", "w0.1", "w0.2", "w0.3"]);
  assert.deepEqual(blockKeys(D, 1), ["u1"]);
  assert.equal(linesText(linesOf(cellsOfKey(D, "u1"))), "2쪽 1줄");
});

test("줄 범위 글: 끊긴 줄과 다른 쪽", () => {
  assert.equal(linesText([[1, 4], [1, 5], [1, 8], [2, 1]]), "1쪽 4~5줄, 8줄, 2쪽 1줄");
  assert.equal(linesText([]), "결과에 없음");
});

test("낱말 칸에는 붙은 나눈 꼴 ⠤ 칸도 들어간다", () => {
  assert.deepEqual(cellsOfKey(D, "w0.1"), [[1, 2, 4], [1, 3, 1], [1, 2, 5]]);
});
