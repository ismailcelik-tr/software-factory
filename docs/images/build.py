"""Draw the README's illustrations. Run: python3 docs/images/build.py"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent

INK = "#1C2531"
SLATE = "#3A4552"
PAPER = "#E8EBEE"
CARD = "#F7F8F9"
EDGE = "#C5CCD3"
YOU = "#F2C230"
CLAUDE = "#3D6DAE"
FACTORY = "#5C6773"
BACK = "#B3261E"
PASS = "#2F7D4F"
TINT = {YOU: "#F6E7B0", CLAUDE: "#D6E1F0", FACTORY: "#D7DCE1"}

TITLE_FONT = "'DIN Alternate','Bahnschrift','Roboto Condensed','Arial Narrow',sans-serif"
BODY_FONT = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def text(x, y, value, size, *, weight=400, fill=INK, font=BODY_FONT, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">{escape(value)}</text>')


def defs():
    markers = "".join(
        f'<marker id="arrow-{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
        for name, color in (("ink", INK), ("back", BACK), ("you", "#B08A10"), ("pass", PASS))
    )
    hazard = (f'<pattern id="hazard" width="18" height="18" patternUnits="userSpaceOnUse" '
              f'patternTransform="rotate(45)"><rect width="9" height="18" fill="{INK}"/>'
              f'<rect x="9" width="9" height="18" fill="{YOU}"/></pattern>')
    return f"<defs>{markers}{hazard}</defs>"


def svg(width, height, body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">'
            f'{defs()}<rect width="{width}" height="{height}" rx="18" fill="{PAPER}"/>{body}</svg>\n')


# --- the factory line --------------------------------------------------------

LINE_W = 1000
COLS = {YOU: 190, CLAUDE: 500, FACTORY: 810}
BOX_W, BOX_H = 268, 104
ROW0, ROW_STEP = 250, 132

STATIONS = [
    ("triage", CLAUDE, "Triage", ["Is it a good problem?", "Five whys to a line of code", "Smallest fix that fits"]),
    ("approve", YOU, "Approve", ["You say yes, by label", "or /factory:approve", "Nothing starts without it"]),
    ("prove", CLAUDE, "Prove", ["Bugs only: the real", "command and its real", "output, in a worktree"]),
    ("build", CLAUDE, "Build", ["Fix the root cause", "Add a test that fails", "without the fix"]),
    ("fast", FACTORY, "Fast gate", ["New test fails on old code", "All tests pass merged", "No risky path"]),
    ("review", CLAUDE, "Review", ["Correctness, shape,", "security: each says", "GREEN or CHANGES"]),
    ("merge", FACTORY, "Merge gate", ["Every check again,", "on the exact commit", "Then merge"]),
    ("after", FACTORY, "Keep checking", ["Tests on main again", "Red: revert the merge", "and stop the line"]),
]


def row_y(row):
    return ROW0 + row * ROW_STEP


def station_box(col, cy, title, lines, *, hazard=False):
    x, y = COLS[col] - BOX_W // 2, cy - BOX_H // 2
    parts = []
    if hazard:
        parts.append(f'<rect x="{x - 6}" y="{y - 6}" width="{BOX_W + 12}" height="{BOX_H + 12}" rx="9" fill="url(#hazard)"/>')
    parts.append(f'<rect x="{x}" y="{y}" width="{BOX_W}" height="{BOX_H}" rx="6" fill="{CARD}" stroke="{EDGE}"/>')
    parts.append(f'<rect x="{x}" y="{y}" width="8" height="{BOX_H}" rx="3" fill="{col}"/>')
    parts.append(text(x + 22, y + 30, title, 23, weight=700, font=TITLE_FONT))
    for i, line in enumerate(lines):
        parts.append(text(x + 22, y + 55 + i * 19, line, 15.5, fill=SLATE))
    return "".join(parts)


def path(d, color, *, dashed=False, marker="ink", width=3):
    dash = ' stroke-dasharray="9 7"' if dashed else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{dash} '
            f'stroke-linejoin="round" marker-end="url(#arrow-{marker})"/>')


def factory_line():
    body = [text(40, 64, "The factory line", 36, weight=700, font=TITLE_FONT),
            text(40, 98, "Each station sits in the column of whoever decides there.", 18, fill=SLATE)]

    heads = {YOU: ("You", "decide what gets built"),
             CLAUDE: ("Claude agents", "do the work"),
             FACTORY: ("cc-factory", "fixed rules, tested code")}
    for col, (name, sub) in heads.items():
        x = COLS[col] - 150
        body.append(f'<rect x="{x}" y="128" width="300" height="{row_y(len(STATIONS)) + 10 - 128}" rx="12" fill="{TINT[col]}"/>')
        body.append(f'<rect x="{x}" y="128" width="300" height="6" rx="3" fill="{col}"/>')
        body.append(text(COLS[col], 164, name, 22, weight=700, font=TITLE_FONT, anchor="middle"))
        body.append(text(COLS[col], 186, sub, 14.5, fill=SLATE, anchor="middle"))

    where = {station[0]: (station[1], row_y(i)) for i, station in enumerate(STATIONS)}

    for (key, col, *_), (nxt, ncol, *__) in zip(STATIONS, STATIONS[1:]):
        x1, y1 = COLS[col], where[key][1] + BOX_H // 2
        x2, y2 = COLS[ncol], where[nxt][1] - BOX_H // 2
        mid = (y1 + y2) // 2
        d = f"M{x1},{y1} V{y2 - 2}" if x1 == x2 else f"M{x1},{y1} V{mid} H{x2} V{y2 - 2}"
        body.append(path(d, INK))

    fx, fy = COLS[FACTORY], where["fast"][1]
    bx, by = COLS[CLAUDE], where["build"][1]
    body.append(path(f"M{fx + 60},{fy - BOX_H // 2} V{by} H{bx + BOX_W // 2 + 4}", BACK, dashed=True, marker="back"))
    ry = where["review"][1]
    left = COLS[CLAUDE] - BOX_W // 2
    body.append(path(f"M{left},{ry} H{left - 14} V{by + 24} H{left + 2}", BACK, dashed=True, marker="back"))

    ny = where["merge"][1]
    body.append(station_box(YOU, ny, "Needs you", ["Risky paths, CI files,", "a failing CI or the", "round limit"], hazard=True))
    yx = COLS[YOU] + BOX_W // 2
    body.append(path(f"M{fx - BOX_W // 2},{fy + 22} H{COLS[YOU]} V{ny - BOX_H // 2 - 8}", "#B08A10", dashed=True, marker="you"))
    body.append(path(f"M{COLS[FACTORY] - BOX_W // 2},{ny} H{yx + 10}", "#B08A10", dashed=True, marker="you"))

    for key, col, title, lines in STATIONS:
        body.append(station_box(col, where[key][1], title, lines))

    end = row_y(len(STATIONS)) + 10
    ax, ay = COLS[FACTORY], where["after"][1] + BOX_H // 2
    body.append(path(f"M{ax},{ay} V{end + 30}", PASS, marker="pass"))
    body.append(f'<rect x="{ax - 120}" y="{end + 34}" width="240" height="44" rx="22" fill="{PASS}"/>')
    body.append(text(ax, end + 62, "Merged, main still green", 17, weight=700, fill="#FFFFFF", anchor="middle"))

    ly = end + 58
    body.append(f'<line x1="40" y1="{ly}" x2="80" y2="{ly}" stroke="{INK}" stroke-width="3"/>')
    body.append(text(90, ly + 5, "work moves on", 15, fill=SLATE))
    body.append(f'<line x1="40" y1="{ly + 28}" x2="80" y2="{ly + 28}" stroke="{BACK}" stroke-width="3" stroke-dasharray="9 7"/>')
    body.append(text(90, ly + 33, "sent back to the builder", 15, fill=SLATE))
    body.append(f'<line x1="300" y1="{ly}" x2="340" y2="{ly}" stroke="#B08A10" stroke-width="3" stroke-dasharray="9 7"/>')
    body.append(text(350, ly + 5, "handed to you", 15, fill=SLATE))

    height = end + 110
    return svg(LINE_W, height, "".join(body), "The factory line: triage, approve, prove, build, fast gate, review, merge gate, keep checking")


# --- the merge gate ----------------------------------------------------------

GATE_W = 1000
CHECKS = [
    ("A person approved it", "and the issue has not changed since", "needs you", YOU),
    ("Three reviewers said GREEN", "correctness, shape and security, on this commit", "back to review", CLAUDE),
    ("The new test fails on the old code", "and passes with the change; old tests untouched", "back to the builder", CLAUDE),
    ("All tests pass", "on the change merged into the current main", "back to the builder", CLAUDE),
    ("No risky path", "CI, secrets, migrations, dependencies, 400+ lines", "needs you", YOU),
    ("CI is green", "PR mode; pinned to the tested commit, never --admin", "back to the builder", CLAUDE),
]
GATE_ROW0, GATE_STEP = 150, 86


def merge_gate():
    body = [text(40, 64, "The merge gate", 36, weight=700, font=TITLE_FONT),
            text(40, 98, "cc-factory merges only when all six hold on the exact commit it merges.", 18, fill=SLATE)]

    plate_h = len(CHECKS) * GATE_STEP + 20
    right = GATE_W - 40
    body.append(f'<rect x="40" y="{GATE_ROW0 - 20}" width="{right - 40}" height="{plate_h}" rx="12" fill="{CARD}" stroke="{EDGE}"/>')
    for i, (check, detail, fail, color) in enumerate(CHECKS):
        y = GATE_ROW0 + i * GATE_STEP
        if i:
            body.append(f'<line x1="64" y1="{y - 4}" x2="{right - 24}" y2="{y - 4}" stroke="{EDGE}"/>')
        body.append(f'<circle cx="82" cy="{y + 36}" r="20" fill="{FACTORY}"/>')
        body.append(text(82, y + 43, str(i + 1), 20, weight=700, fill="#FFFFFF", font=TITLE_FONT, anchor="middle"))
        body.append(text(120, y + 32, check, 21, weight=700, font=TITLE_FONT))
        body.append(text(120, y + 56, detail, 15.5, fill=SLATE))
        chip_w = 14 + len(fail) * 8.6
        chip_x = right - 24 - chip_w
        body.append(f'<rect x="{chip_x}" y="{y + 20}" width="{chip_w}" height="28" rx="14" fill="{TINT[color]}"/>')
        body.append(text(chip_x + chip_w / 2, y + 39, fail, 14, weight=600, fill=INK, anchor="middle"))

    # The boom: the change passes below only when every check above holds.
    by = GATE_ROW0 - 20 + plate_h + 46
    body.append(path(f"M{GATE_W // 2},{GATE_ROW0 - 20 + plate_h} V{by - 16}", INK))
    body.append(f'<rect x="40" y="{by - 34}" width="30" height="92" rx="6" fill="{FACTORY}"/>')
    body.append(f'<circle cx="55" cy="{by - 18}" r="8" fill="{BACK}"/>')
    body.append(f'<rect x="70" y="{by - 2}" width="{right - 70}" height="30" rx="6" fill="url(#hazard)" stroke="{INK}" stroke-width="2"/>')
    body.append(f'<rect x="{GATE_W // 2 - 190}" y="{by - 8}" width="380" height="42" rx="8" fill="{INK}"/>')
    body.append(text(GATE_W // 2, by + 19, "Stays down until all six pass", 19, weight=700, fill="#FFFFFF", font=TITLE_FONT, anchor="middle"))
    body.append(path(f"M{GATE_W // 2},{by + 34} V{by + 70}", PASS, marker="pass"))

    fy = by + 76
    body.append(f'<rect x="40" y="{fy}" width="{right - 40}" height="64" rx="12" fill="{TINT[FACTORY]}"/>')
    body.append(text(64, fy + 28, "After the merge", 19, weight=700, font=TITLE_FONT))
    body.append(text(64, fy + 50, "Tests run on main again. Red means an automatic revert and a stopped line until you run /factory:resume.", 15, fill=SLATE))

    return svg(GATE_W, fy + 96, "".join(body), "The merge gate: six checks that must all pass before cc-factory merges")


def main() -> None:
    (OUT / "factory-line.svg").write_text(factory_line(), encoding="utf-8")
    (OUT / "merge-gate.svg").write_text(merge_gate(), encoding="utf-8")
    print("wrote factory-line.svg and merge-gate.svg")


if __name__ == "__main__":
    main()
