"""성능 지표 그래프 — 규칙 수 추이 · 규칙 확인 내역 · 왕복 검증 ① · ③ 다른 낱말 원인 (12-21 사용자 요구).

실행: uv run --group ueb-local --with matplotlib python scripts/metrics_chart.py [무작위 원고 수, 기본 1000]
      → out/metrics/지표_YYYYMMDD.png  (out/은 커밋하지 않음)

숫자는 그때그때 계산합니다: 시험·규칙·골든은 scripts/stats.py의 collect(), 왕복 검증은 scripts/roundtrip.py.
규칙 수 추이만 지난 기록이라 아래 HISTORY에 손으로 둡니다(근거: .claude/ROADMAP.md·docs/decisions.md).
matplotlib은 엔진 의존성에 넣지 않고 `--with`로만 씁니다.
"""
import runpy
import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import stats  # noqa: E402

# 시험으로 확인된 규칙 수의 지난 기록 (날짜, 확인 수, 분모, 무엇 때문에)
HISTORY = [
    ("12-16", 150, 219, "규칙\n채우기"),
    ("12-17", 153, 219, "2024\n개정"),
    ("12-17", 154, 219, "R08-024"),
    ("12-17", 156, 220, "예외\n검증"),
    ("12-18", 157, 221, "R16-029"),
    ("12-21", 165, 221, "규칙\n커버리지"),
    ("12-21", 167, 221, "골든\n대조"),
]

# ③ 다른 낱말의 원인: 「ueb 역번역기」는 liblouis가 원문을 되찾아 자동으로 가름(roundtrip.classify_diffs).
# 「사람이 가름」으로 남은 낱말만 사람이 가른 결과를 여기 둠(12-21 decisions.md). 없는 낱말은 「미분류」
CAUSE = {"đuro": "번역기", "đorđević": "번역기", "barič": "역번역기 둘 다"}

# 시각화 지침의 기본 팔레트(밝은 면): 범주 1~3번, 글자·눈금은 회색
SURFACE, INK, INK2, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
MUTED = "#b3b3b3"


def _style(ax, title: str, sub: str) -> None:
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=22)
    ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=9, color=INK2, va="bottom")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def rules_trend(ax, now: tuple[int, int]) -> None:
    hist = HISTORY[:-1] + [(HISTORY[-1][0], now[0], now[1], HISTORY[-1][3])]
    xs = range(len(hist))
    ys = [h[1] for h in hist]
    ax.axhline(now[1], color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(len(hist) - 1, now[1] + 1.5, f"활용 규칙 {now[1]}", color=INK2, fontsize=9, ha="right")
    ax.plot(xs, ys, color=S1, linewidth=2, marker="o", markersize=7,
            markeredgecolor=SURFACE, markeredgewidth=2, zorder=3)
    for x, (d, n, total, why) in zip(xs, hist):
        if x in (0, len(hist) - 2, len(hist) - 1):
            ax.annotate(f"{n}", (x, n), textcoords="offset points", xytext=(0, -18), ha="center",
                        fontsize=10, fontweight="bold", color=INK)
    ax.set_xticks(list(xs), [f"{h[0]}\n{h[3]}" for h in hist], fontsize=8.5, linespacing=1.3)
    ax.set_ylim(140, now[1] + 8)
    ax.grid(axis="x", visible=False)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    _style(ax, "시험으로 확인된 규칙 수", "시험 표시(@pytest.mark.rule)의 서로 다른 규칙 번호 · 점선은 1차 분모")


def rules_breakdown(ax, rules: tuple[int, int], cls: dict, golden: tuple[int, int]) -> None:
    """두 막대 모두 「전체 = 100%」 — 개수가 다른 두 묶음을 같은 칸 수 축에 두지 않음."""
    done, total = rules
    g, gt = golden
    parts = [("시험으로 확인", done, S1), ("지금 시험할 수 있음(A)", cls["A"], MUTED),
             ("1차 범위 밖(B)", cls["B"], S2), ("사람 판단·번역기 몫(C)", cls["C"], S3)]
    left = 0.0
    for label, n, c in parts:
        if not n:
            continue
        w = n / total
        ax.barh([1], [w], left=left, color=c, height=0.42, edgecolor=SURFACE, linewidth=2, label=f"{label} {n}")
        ax.text(left + w / 2, 1, f"{n}", ha="center", va="center", color="#ffffff" if c == S1 else INK,
                fontsize=11, fontweight="bold")
        left += w
    ax.barh([0], [1], color=GRID, height=0.42)
    ax.barh([0], [g / gt], color=S1, height=0.42, edgecolor=SURFACE, linewidth=2)
    ax.text(g / gt / 2, 0, f"{g} / {gt}", ha="center", va="center", color="#ffffff", fontsize=11, fontweight="bold")
    ax.set_yticks([0, 1], ["골든 정답\n작성자 대조", f"활용 규칙\n{total}개"], fontsize=9)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.5, 1.95)
    ax.set_xticks([0, .25, .5, .75, 1], ["0", "25%", "50%", "75%", "100%"])
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK2, ncols=2, bbox_to_anchor=(0, 1.0))
    _style(ax, f"규칙 {done}/{total} 확인 · 골든 {g}/{gt} 대조",
           "막대마다 전체 = 100% · 남은 규칙 분류는 docs/rule_coverage.md")


def roundtrip_status(ax, ok: list[dict], n_fuzz: int) -> None:
    def tot(f):
        return sum(f(x["rep"]) for x in ok)
    rows = [("같음", tot(lambda r: r.count("status", "same")), S1),
            ("줄 끝 하이픈 모호 (종이로 못 가름)", tot(lambda r: r.count("status", "hyphen")), S1),
            ("경계 모호 (단락·목록 경계)", tot(lambda r: r.count("status", "regrouped")), S1),
            ("이어진 가운데 줄", tot(lambda r: r.count("status", "joined")), S1),
            ("점자 다름", tot(lambda r: r.count("status", "braille")), S2),
            ("빠짐", tot(lambda r: r.count("status", "missing")), S2),
            ("남음", tot(lambda r: r.count("status", "extra")), S2)]
    allb = sum(n for _, n, _ in rows)
    rows = rows[::-1]
    ys = range(len(rows))
    ax.barh(list(ys), [n for _, n, _ in rows], color=[c for *_, c in rows], height=0.6)
    for y, (label, n, c) in zip(ys, rows):
        ax.text(n + allb * 0.01, y, f"{n:,}  ({n / allb:.1%})", va="center", fontsize=9, color=INK)
    ax.set_yticks(list(ys), [r[0] for r in rows], fontsize=9)
    ax.set_xlim(0, allb * 0.95)
    bad_b = sum(not x["rep"].braille_ok for x in ok)
    bad_s = sum(not x["rep"].structure_ok for x in ok)
    _style(ax, f"왕복 검증 ① 점자 — 블록 {allb:,}개",
           f"문서 {len(ok)}개(무작위 {n_fuzz}) · 파랑 합격 계열, 주황 차이 · ① 다른 문서 {bad_b} · ② {bad_s}")


def text_causes(ax, texts: list[tuple[str, tuple]]) -> None:
    names = [n for n, _ in texts]
    causes = ["번역기", "ueb 역번역기", "역번역기 둘 다", "미분류"]
    colors = {"번역기": S2, "ueb 역번역기": S3, "역번역기 둘 다": S1, "미분류": MUTED}
    counts = {c: [] for c in causes}
    for _, m in texts:
        k = {c: 0 for c in causes}
        for _op, a, _b, _ctx, cause in m["diffs"]:
            k[cause if cause != "사람이 가름" else CAUSE.get(" ".join(a), "미분류")] += 1
        for c in causes:
            counts[c].append(k[c])
    ys = list(range(len(names)))[::-1]
    left = [0] * len(names)
    for c in causes:
        if not any(counts[c]):
            continue
        ax.barh(ys, counts[c], left=left, color=colors[c], height=0.38, edgecolor=SURFACE, linewidth=2, label=c)
        left = [a + b for a, b in zip(left, counts[c])]
    for y, (name, m), n in zip(ys, texts, left):
        t, s1, s2 = m["total"], m["same"], m["same2"]
        extra = f" · liblouis {s2 / t:.1%}" if s2 is not None else ""
        ax.text(n + 0.08, y, f"다른 낱말 {n} · 일치 {s1:,}/{t:,} ({s1 / t:.1%}){extra}", va="center", fontsize=9, color=INK)
    ax.set_yticks(ys, names, fontsize=9)
    ax.set_xlim(0, max(left) + 4.2)
    ax.set_ylim(-0.7, len(names) - 0.3)
    ax.xaxis.get_major_locator().set_params(integer=True)
    ax.legend(loc="upper right", frameon=False, fontsize=9, labelcolor=INK2, ncols=2)
    _style(ax, "③ 글 — 원문 ↔ 역번역 다른 낱말의 원인",
           "합격선: 수치 없이 원인 목록 · ueb 역번역기 착오는 liblouis로 자동 가름")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    n_fuzz = int(argv[0]) if argv else 1000
    s = stats.collect()
    rt = runpy.run_path(str(ROOT / "scripts" / "roundtrip.py"), run_name="metrics")
    local = rt["translators"].LocalUebTranslator()
    back = lambda b: local._conv.braille_to_text(b, 2)      # noqa: E731
    back2 = rt["louis_back"]()
    ok, texts = [], []
    for name, data, tr, cfg, has_text in rt["docs"](n_fuzz, local):
        try:
            x = rt["run"](name, data, tr, cfg, back=back if has_text else None, back2=back2 if has_text else None)
        except Exception:                                       # IR 거부(무작위 원고)는 그래프 밖
            continue
        if "rep" in x:
            ok.append(x)
            if "text" in x:
                texts.append((name.split(" (")[0], x["text"]))

    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(2, 2, figsize=(15, 9.5), facecolor=SURFACE)
    rules_trend(axes[0][0], (s["rules"][0], s["rules"][1]))
    rules_breakdown(axes[0][1], (s["rules"][0], s["rules"][1]), s["classes"], s["golden"])
    roundtrip_status(axes[1][0], ok, n_fuzz)
    text_causes(axes[1][1], texts)
    b = s["base"]
    fig.suptitle("영어 점자 서식 엔진 — 성능 지표", x=0.015, ha="left", fontsize=17, fontweight="bold", color=INK)
    fig.text(0.015, 0.935, f"기준 {s['commit']} · {s['date']} · 시험 {b.get('passed', 0)} 통과 · "
             f"xfail {b.get('xfailed', 0)} · 건너뜀 {b.get('skipped', 0)}", fontsize=10, color=INK2)
    fig.tight_layout(rect=(0, 0, 1, 0.92), h_pad=3.5, w_pad=3)
    dest = ROOT / "out" / "metrics" / f"지표_{date.today():%Y%m%d}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=150, facecolor=SURFACE)
    print(f"→ {dest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
