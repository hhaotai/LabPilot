"""Generate the README figures and linked case report from the same offline calculation."""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from labpilot import __version__
from labpilot.rounds_study import public_study
from labpilot.rounds_view import render_markdown

INK = "#11283D"
MUTED = "#4C6273"
TEAL = "#087B71"
CORAL = "#BC4B32"
FONT = "Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif"
MONO = "SFMono-Regular, Consolas, Liberation Mono, monospace"


def text(x, y, s, size=20, weight=500, fill=INK, anchor="start", mono=False, spacing=0):
    return (
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{MONO if mono else FONT}" '
        f'font-weight="{weight}" font-size="{size}" letter-spacing="{spacing}" fill="{fill}">'
        f"{escape(str(s))}</text>"
    )


def svg(height, title, desc, parts, *, width=1120):
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title>',
            f'<desc id="desc">{escape(desc)}</desc>',
            *parts,
            "</svg>",
            "",
        ]
    )


def download(client):
    title = f"Download the LabPilot skill for {client}"
    color = "#086C63" if client == "Codex" else "#17354B"
    width = 142 if client == "Codex" else 178
    parts = [
        f'<rect x=".5" y=".5" width="{width - 1}" height="43" rx="9" fill="{color}" stroke="#6CCFC3" stroke-opacity=".55"/>',
        '<path d="M22 12v13m-5-5 5 5 5-5M14 26v4h16v-4" fill="none" stroke="#BCF4E6" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>',
        text(41, 27.5, client, 16, 650, "#FFFFFF"),
        text(width - 14, 26.5, "ZIP", 12, 500, "#CCEBE6", "end", mono=True, spacing=0.7),
    ]
    return svg(
        44, title, "Project skill with offline examples for Python 3.10+", parts, width=width
    )


def banner(result):
    witnesses = result["examples"]["opposite"]
    if len(witnesses) != 2 or witnesses[0]["id"] != witnesses[1]["id"]:
        raise ValueError("封面需要同题的两条相反轨迹")
    qid = witnesses[0]["id"]
    mint = "#65EAD0"
    peach = "#FFAA87"
    parts = [
        '<defs><linearGradient id="bg" x2="100%" y2="54%"><stop stop-color="#081727"/><stop offset="1" stop-color="#102F3B"/></linearGradient>',
        '<pattern id="grid" width="23" height="23" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#9ED8D4" opacity=".13"/></pattern></defs>',
        '<rect width="1120" height="250" rx="20" fill="url(#bg)"/>',
        '<rect x="475" y="0" width="645" height="250" rx="20" fill="url(#grid)"/>',
        '<path d="M473 38V212" stroke="#305263" stroke-width="1.2"/>',
        # Lab flask, with an observation linked to a point outside the vessel.
        '<g transform="translate(49 65)" stroke-linecap="round" stroke-linejoin="round">',
        '<path d="M22 6H51M28 6V29L6 66Q2 75 13 75H60Q70 75 66 66L53 43" fill="none" stroke="#F1F8FA" stroke-width="5.5"/>',
        '<path d="M45 6V25" stroke="#F1F8FA" stroke-width="5.5"/>',
        '<path d="M22 56L35 45L43 49L65 25" fill="none" stroke="#63EAD0" stroke-width="4.5"/>',
        '<circle cx="65" cy="25" r="6.5" fill="#63EAD0"/><circle cx="22" cy="56" r="4" fill="#63EAD0"/></g>',
        text(139, 136, "LabPilot", 80, 700, "#F6FAFF", spacing=-3.6),
        text(52, 185, "Research evidence for coding agents", 22, 400, "#BCD1DD"),
        text(517, 51, qid.upper().replace("_", " "), 16, 600, "#9AB8C8", mono=True, spacing=1.1),
        text(1070, 51, "QUESTION TRACE", 14, 500, mint, anchor="end", mono=True, spacing=1.5),
    ]
    xs = [719, 827, 935, 1043]
    for x, stage in zip(xs, ("Start", "R1", "R2", "R3")):
        parts.append(text(x, 88, stage, 16, 600, "#ADC8D4", "middle", mono=True))
    for y, row in zip((127, 190), witnesses):
        parts += [
            text(517, y + 7, row["group"], 22, 600, "#ECF6FC"),
            f'<path d="M{xs[0]} {y}H{xs[-1]}" stroke="#567681" stroke-width="2"/>',
        ]
        for x, hit in zip(xs, row["scores"]):
            color = mint if hit else peach
            parts.append(f'<circle cx="{x}" cy="{y}" r="16" fill="{color}"/>')
            path = "M-7 0l5 5 9-10" if hit else "M-5 -5l10 10m0-10L-5 5"
            parts.append(
                f'<path transform="translate({x} {y})" d="{path}" fill="none" stroke="#0D2636" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>'
            )
    desc = " ".join(
        row["group"] + " " + ", ".join("correct" if h else "wrong" for h in row["scores"]) + "."
        for row in witnesses
    )
    return svg(250, "LabPilot · " + __version__ + " · " + qid, desc, parts)


def change_chart(result):
    rows = [result["rounds"][k] for k in ("r0_r1", "r1_r2", "r2_r3")]
    n = rows[0]["n"]
    cohorts = result["coverage"]["groups"]
    x0 = 390
    scale = min(
        465 / max(1, max(r["gains"] for r in rows)), 180 / max(1, max(r["losses"] for r in rows))
    )
    parts = [
        '<rect x="1" y="1" width="1118" height="428" rx="19" stroke="#D3DFE4" stroke-width="2" fill="#F9FBFB"/>',
        text(44, 56, "What changed after each round?", 33, 700, INK, spacing=-0.8),
        text(
            44,
            91,
            f"DebateLedger    /    MMLU-Pro    /    {n:,} debates    /    {cohorts} models",
            18,
            400,
            MUTED,
        ),
        '<path d="M44 117H1075" stroke="#D6E1E6"/>',
        text(x0 - 21, 154, "Correct to wrong", 18, 650, CORAL, "end"),
        text(x0 + 21, 154, "Wrong to correct", 18, 650, TEAL),
        text(1058, 154, "Net change", 18, 650, INK, "end"),
        '<path d="M390 169V378" stroke="#78919E" stroke-width="1.5"/>',
    ]
    for i, r in enumerate(rows):
        y = 200 + i * 72
        left = r["losses"] * scale
        right = r["gains"] * scale
        parts += [
            text(44, y + 8, "Round " + str(i + 1), 22, 600),
            f'<rect x="{x0 - left:.2f}" y="{y - 15}" width="{left:.2f}" height="30" fill="#ED876C"/>',
            f'<rect x="{x0}" y="{y - 15}" width="{right:.2f}" height="30" fill="#18A690"/>',
            text(round(x0 - left - 12, 2), y + 7, r["losses"], 21, 650, CORAL, "end", True),
            text(round(x0 + right + 12, 2), y + 7, r["gains"], 21, 650, TEAL, mono=True),
            text(1058, y + 9, f"{r['net']:+}", 29, 700, INK, "end", True),
        ]
        if i != 2:
            parts.append(f'<path d="M44 {y + 36}H1075" stroke="#E4EBEE"/>')
    parts += [
        text(
            44,
            403,
            "Each row compares the same debates with the preceding vote. Round 1 starts from the initial vote.",
            17,
            400,
            MUTED,
        )
    ]
    desc = " ".join(
        f"Round {i + 1} corrected {r['gains']} and lost {r['losses']}, net {r['net']:+}."
        for i, r in enumerate(rows)
    )
    return svg(430, "Round-by-round corrections and regressions", desc, parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify committed visuals and report without changing files",
    )
    args = parser.parse_args()
    study = public_study()
    report = ROOT / "examples" / "rounds" / "REPORT.md"
    assets = ROOT / "docs" / "assets"
    files = {
        assets / "labpilot.svg": banner(study.main),
        assets / "codex.svg": download("Codex"),
        assets / "claude.svg": download("Claude Code"),
        assets / "rounds.svg": change_chart(study.main),
        report: render_markdown(study, report),
    }
    for path, content in files.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != content.encode():
                raise SystemExit(f"Outdated artifact: {path.name}")
        else:
            if path.resolve() != path or path.is_symlink():
                raise SystemExit(f"Refusing redirected path: {path.name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
