"""Checks of check_round.py in a temporary folder. Standard library only.

  python design/panel-review/test_check_round.py

Makes a small project with one panel round in it, breaks the round one way
at a time, and prints one line for each check. Exit 1 if a check fails.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "panel-review" / "scripts" / "check_round.py"
FAILED = []

BRIEF = """PANEL-BRIEF: {lens}

You are one reviewer on a panel. Each reviewer has a different lens. You
will not see the other reports.

READ-ONLY. Do not change, create or delete a file. Return a report only.

Subject: the build of a small tool.

Goal: the build finishes in under a minute, and no test is
removed. Every recommendation must serve this goal.

Your lens: {lens}. {premise}
Push this premise as far as the evidence allows.

Start with these. Go wider inside the project when your lens needs it, and
say where you went:
- research/build-panel/evidence.md
Read no other brief, report or panel record. Your report stands on the
project and on this evidence.

Skills: use only none.

Questions:
1. Where does the time go?

Report shape, about 800 words:
1. Bias
7. Anything else: what fits no heading above
Section 7 is the last section of the report.
"""
LENSES = {"cost": "Money first.", "speed": "Seconds first.", "change": "Next year first."}
BLOCK = """Goal: the build finishes in under a minute, and no test is removed.
Lenses:
- cost: money first. Expected headline: cut the matrix
- speed: seconds first. Expected headline: cache the compile
- change: next year first. Expected headline: split the suite
Model and effort: Sonnet, high
Expected cost: 300k tokens
"""
SYNTHESIS = "\n\n".join(f"## {i}. {h}\ntext" for i, h in enumerate(
    ["Synthesis", "Verified", "Left out", "Open choices", "Next", "Cost",
     "If it should be built"], 1)) + "\n\n## Process notes\ntext\n"


def run(when, folder, *more):
    p = subprocess.run([sys.executable, str(SCRIPT), when, str(folder), *map(str, more)],
                       capture_output=True, text=True, encoding="utf-8", cwd=folder.parents[1])
    return p.returncode, p.stdout + p.stderr


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + (f"\n      {detail}" if not ok else ""))
    if not ok:
        FAILED.append(name)


def make(tmp):
    """A project with an earlier panel's record and a new round that is ready to dispatch."""
    proj = tmp / "proj"
    old = proj / "research" / "old-panel"
    rnd = proj / "research" / "build-panel"
    for d in (old, rnd / "briefs"):
        d.mkdir(parents=True)
    (proj / ".git").mkdir()
    (old / "synthesis.md").write_text(SYNTHESIS, encoding="utf-8")
    (old / "timings.md").write_text("42 s\n", encoding="utf-8")
    (rnd / "evidence.md").write_text("Stand-ins: none.\nSee src/build.py.\n", encoding="utf-8")
    for lens, premise in LENSES.items():
        (rnd / "briefs" / f"{lens}.md").write_text(
            BRIEF.format(lens=lens, premise=premise), encoding="utf-8")
    block = tmp / "scratch" / "block.md"
    block.parent.mkdir()
    block.write_text(BLOCK, encoding="utf-8")
    return rnd, block


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def before_case(name, change, expect):
    with tempfile.TemporaryDirectory() as t:
        rnd, block = make(Path(t))
        change(rnd, block)
        code, out = run("before", rnd, "--block", block)
        check(name, code == 1 and expect in out, out)


def after_case(name, change, expect, code_wanted=1):
    with tempfile.TemporaryDirectory() as t:
        rnd, block = make(Path(t))
        finish(rnd, block)
        change(rnd)
        code, out = run("after", rnd)
        check(name, code == code_wanted and expect in out, out)


def finish(rnd, block):
    (rnd / "reports").mkdir()
    for lens in LENSES:
        (rnd / "reports" / f"{lens}.md").write_text("1. Bias\ntext\n", encoding="utf-8")
    (rnd / "synthesis.md").write_text(SYNTHESIS, encoding="utf-8")
    (rnd / "dispatch.md").write_text(block.read_text(encoding="utf-8"), encoding="utf-8")


with tempfile.TemporaryDirectory() as t:
    rnd, block = make(Path(t))
    code, out = run("before", rnd, "--block", block)
    check("before: a round in order passes and prints the block",
          code == 0 and "Expected headline: cache the compile" in out, out)
    code, out = run("before", rnd)
    check("before: no dispatch block fails", code == 1 and "no dispatch block" in out, out)
    finish(rnd, block)
    code, out = run("after", rnd)
    check("after: a saved round in order passes", code == 0 and "form is in order" in out, out)
    code, out = run("before", rnd, "--block", block)
    check("before: a folder that holds reports fails",
          code == 1 and "already holds reports" in out, out)

before_case("before: two briefs fail",
            lambda r, b: (r / "briefs" / "cost.md").unlink(), "2 round-one briefs")
before_case("before: a brief with no Skills: line fails",
            lambda r, b: edit(r / "briefs" / "cost.md", "Skills: use only none.\n", ""),
            "lacks a Skills: line")
before_case("before: a brief that does not limit reading to its own brief fails",
            lambda r, b: edit(r / "briefs" / "speed.md", "Read no other brief", "Read any brief"),
            "lacks the line 'Read no other brief")
before_case("before: a brief that does not name its last section fails",
            lambda r, b: edit(r / "briefs" / "speed.md",
                              "Section 7 is the last section of the report.\n", ""),
            "lacks the line 'Section 7")
before_case("before: a question changed in one brief fails",
            lambda r, b: edit(r / "briefs" / "change.md", "Where does the time go?",
                              "Is the cache the cause?"),
            "differs from briefs/change.md outside the lens")
before_case("before: a pack that names a synthesis fails",
            lambda r, b: edit(r / "evidence.md", "See src/build.py.",
                              "See research/old-panel/synthesis.md."),
            "a synthesis or a report of another panel")
before_case("before: a brief that names a file inside another panel's record fails",
            lambda r, b: edit(r / "briefs" / "cost.md", "- research/build-panel/evidence.md",
                              "- research/build-panel/evidence.md\n- research/old-panel/timings.md"),
            "inside another panel's record")
before_case("before: a dispatch block inside the round's folder fails",
            lambda r, b: (r / "dispatch.md").write_text(BLOCK, encoding="utf-8"),
            "holds expected headlines")
before_case("before: a block with two expected headlines fails",
            lambda r, b: edit(b, "- change: next year first. Expected headline: split the suite\n", ""),
            "2 lens lines with an expected headline")
before_case("before: a block whose goal is not the briefs' goal fails",
            lambda r, b: edit(b, "and no test is removed", "by caching"),
            "not the briefs' goal line")
before_case("before: a block with no cost fails",
            lambda r, b: edit(b, "Expected cost: 300k tokens\n", ""), "lacks an Expected cost")

after_case("after: two reports fail",
           lambda r: (r / "reports" / "cost.md").unlink(), "2 reports saved for 3")
after_case("after: a condensed report fails",
           lambda r: edit(r / "reports" / "cost.md", "1. Bias",
                          "(condensed faithfully from the hand-back)\n1. Bias"),
           "not the reviewer's own text")
after_case("after: a report marked NOT VERBATIM passes and is told to the owner",
           lambda r: edit(r / "reports" / "cost.md", "1. Bias",
                          "NOT VERBATIM: the hand-back was cut at 4000 words.\n1. Bias"),
           "TELL THE OWNER  reports/cost.md is not word for word", 0)
after_case("after: a planning agent's closing section is told to the owner",
           lambda r: edit(r / "reports" / "speed.md", "text",
                          "text\n### Critical Files for Implementation\n- a.py"),
           "did not run on the panel-reviewer type", 0)
after_case("after: a synthesis with a section dropped fails",
           lambda r: edit(r / "synthesis.md", "## 3. Left out\ntext\n\n", ""),
           "no heading for: Left out")
after_case("after: no process notes fails",
           lambda r: edit(r / "synthesis.md", "## Process notes\ntext\n", ""),
           "no process notes saved")
after_case("after: no saved dispatch block fails",
           lambda r: (r / "dispatch.md").unlink(), "dispatch block is not saved")
after_case("after: no saved briefs fails",
           lambda r: [p.unlink() for p in (r / "briefs").glob("*.md")], "0 round-one briefs saved")

print(f"\n{len(FAILED)} failed" if FAILED else "\nall checks passed")
sys.exit(1 if FAILED else 0)
