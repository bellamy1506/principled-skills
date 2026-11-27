"""Check the form of one panel round. Standard library only.

  python scripts/check_round.py before FOLDER --block FILE
  python scripts/check_round.py after FOLDER

FOLDER is the round's folder: the evidence pack and the briefs, and later
the reports, the synthesis and the dispatch block. FILE is the dispatch
block, kept outside FOLDER until every report is back.

`before` runs when the briefs are written and nothing is dispatched. It
prints the block to post in chat. `after` runs when the round is saved.

This checks form. It cannot judge the lenses, the evidence or the
synthesis. A line that starts with FAIL makes the exit code 1: correct it
and run again. A line that starts with TELL THE OWNER does not; put it in
your report.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

MARK = "PANEL-BRIEF:"
BRIEF_PARTS = [
    ("the read-only line", r"^READ-ONLY"),
    ("a Goal: line", r"^Goal:"),
    ("a Your lens: paragraph", r"^Your lens:"),
    ("a Skills: line", r"^Skills:"),
    ("a Questions: list", r"^Questions:"),
    ("the line 'Read no other brief, report or panel record'", r"Read no other brief"),
    ("the line 'Section 7 is the last section of the report'", r"Section 7 is the last"),
]
SECTIONS = [
    ("Synthesis", r"synthesis"), ("Verified", r"verified"), ("Left out", r"left out"),
    ("Open choices", r"open choice"), ("Next", r"\bnext\b"), ("Cost", r"\bcost\b"),
    ("If it should be built", r"\bbuilt\b"),
]
NOT_WORD_FOR_WORD = re.compile(r"condensed|summari[sz]ed|paraphrased|abridged|retyped", re.I)
HEADING = re.compile(r"^\s*(#+|\d+[.)]|\*\*)")
TOKEN = re.compile(r"[^\s`'\"()<>\[\],;|*]+")
OUT = {"fail": 0}


def fail(msg):
    OUT["fail"] += 1
    print(f"FAIL  {msg}")


def tell(msg):
    print(f"TELL THE OWNER  {msg}")


def read(p):
    return p.read_text(encoding="utf-8", errors="replace")


def squeeze(s):
    return " ".join(s.split())


class Round:
    def __init__(self, folder, pack=None):
        self.folder = folder
        self.briefs, self.second, self.reports, self.others = {}, {}, [], []
        for p in sorted(folder.rglob("*.md")):
            lines = read(p).splitlines()
            at = next((i for i, l in enumerate(lines) if l.startswith(MARK)), None)
            if at is not None:
                body = lines[at:]
                while body and body[-1].strip() in ("", "```"):
                    body.pop()
                (self.second if "round 2" in body[0].lower() else self.briefs)[p] = body
            elif "report" in p.name.lower() or p.parent.name.lower().startswith("report"):
                self.reports.append(p)
            else:
                self.others.append(p)
        self.packs = [pack] if pack else [p for p in self.others
                                           if p.name.lower().startswith("evidence")]

    def name(self, p):
        try:
            return p.relative_to(self.folder).as_posix()
        except ValueError:
            return str(p)


def paragraph(lines, start):
    """The lines of the paragraph that begins with `start`."""
    out = []
    for l in lines:
        if out and not l.strip():
            break
        if out or l.startswith(start):
            out.append(l)
    return out


def brief_goal(lines):
    text = squeeze(" ".join(paragraph(lines, "Goal:")))[len("Goal:"):]
    return squeeze(text.replace("Every recommendation must serve this goal.", ""))


def shared_body(lines):
    """A brief without its first line and its lens paragraph."""
    out, in_lens = [], False
    for l in lines[1:]:
        if l.startswith("Your lens:"):
            in_lens = True
        elif in_lens and (l.startswith("Push this premise") or not l.strip()):
            in_lens = False
        if not in_lens:
            out.append(l.rstrip())
    return out


def roots(folder):
    found = [Path.cwd(), folder]
    for d in [folder, *folder.parents]:
        if (d / ".git").exists():
            found.append(d)
            break
    return found


def pointers(rnd, p, text):
    """FAIL for each path in `text` that leads to another panel's work."""
    seen = set()
    for tok in TOKEN.findall(text):
        tok = tok.rstrip(".,:")
        if ("/" not in tok and "\\" not in tok and not re.search(r"\.\w{1,5}$", tok)) or tok in seen:
            continue
        seen.add(tok)
        parts = [s.lower() for s in re.split(r"[/\\]", tok) if s]
        if not parts or "://" in tok:
            continue
        base = parts[-1]
        if base.startswith("synthesis") or "reports" in parts or re.match(r"report[-_.]", base):
            fail(f"{rnd.name(p)} names `{tok}`: a synthesis or a report of another panel. "
                 "Put its verified facts in the pack and remove the path.")
            continue
        for root in roots(rnd.folder):
            try:
                hit = Path(tok) if Path(tok).is_absolute() else root / tok
                if not hit.exists():
                    continue
                hit = hit.resolve()
            except OSError:
                continue
            d = hit if hit.is_dir() else hit.parent
            mine = rnd.folder.resolve()
            if d != mine and mine not in d.parents and d not in mine.parents \
                    and any(d.glob("synthesis*")):
                fail(f"{rnd.name(p)} names `{tok}`: it is inside another panel's record. "
                     "Put its figures in the pack and remove the path.")
            break


def before(rnd, block):
    n = len(rnd.briefs)
    if n < 3 or n % 2 == 0:
        fail(f"{n} round-one briefs found in {rnd.folder} (a file is a brief when a line "
             f"starts with {MARK}). A panel has three, or another odd number at the owner's word.")
    if not rnd.packs:
        fail("no evidence pack found (a file named evidence*.md, or --pack FILE).")
    for p, lines in rnd.briefs.items():
        missing = [what for what, rx in BRIEF_PARTS
                   if not any(re.search(rx, l) for l in lines)]
        if missing:
            fail(f"{rnd.name(p)} lacks " + "; ".join(missing) + ".")
        pointers(rnd, p, "\n".join(lines))
    for p in rnd.packs:
        if p.is_file():
            pointers(rnd, p, read(p))
    items = list(rnd.briefs.items())
    for p, lines in items[1:]:
        a, b = shared_body(items[0][1]), shared_body(lines)
        if a != b:
            diff = [l for l in difflib.unified_diff(a, b, lineterm="", n=0)
                    if l[:1] in "+-" and l[:3] not in ("+++", "---")][:4]
            fail(f"{rnd.name(p)} differs from {rnd.name(items[0][0])} outside the lens "
                 "paragraph:\n      " + "\n      ".join(diff))
    if rnd.reports:
        fail("the folder already holds reports: " + ", ".join(map(rnd.name, rnd.reports))
             + ". `before` is for a round that is not dispatched.")
    kept = [p for p in rnd.others if read(p).count("Expected headline") >= 1]
    if kept:
        fail("a file in the round's folder holds expected headlines: "
             + ", ".join(map(rnd.name, kept)) + ". Move it out until the reports are back.")
    if block is None:
        fail("no dispatch block. Write it to a file outside the project and pass --block FILE.")
        return
    if not block.is_file():
        fail(f"no file at {block}.")
        return
    mine = rnd.folder.resolve()
    if mine == block.resolve().parent or mine in block.resolve().parents:
        fail(f"{block} is inside the round's folder. Move it out until the reports are back.")
    text = read(block).strip()
    for what, rx in (("a Goal: line", r"^Goal:"), ("a Lenses: line", r"^Lenses:"),
                     ("a Model and effort: line", r"^Model and effort:\s*\S"),
                     ("an Expected cost: line", r"^Expected cost:\s*\S")):
        if not re.search(rx, text, re.M):
            fail(f"the dispatch block lacks {what}.")
    heads = len(re.findall(r"^\s*[-*] .*Expected headline:\s*\S", text, re.M))
    if heads != n:
        fail(f"the dispatch block has {heads} lens lines with an expected headline; "
             f"the round has {n} briefs.")
    m = re.search(r"^Goal:(.*?)^Lenses:", text, re.M | re.S)
    if m and items and squeeze(m.group(1)) != brief_goal(items[0][1]):
        fail("the Goal: in the dispatch block is not the briefs' goal line, word for word.")
    if not OUT["fail"]:
        print("Post this block in chat as it is, in the message that dispatches:\n")
        print(text + "\n")


def after(rnd):
    n = len(rnd.briefs)
    if n < 3:
        fail(f"{n} round-one briefs saved. Save each brief as it was sent.")
    if not rnd.packs:
        fail("no evidence pack saved (a file named evidence*.md, or --pack FILE).")
    if len(rnd.reports) < max(n, 3):
        fail(f"{len(rnd.reports)} reports saved for {max(n, 3)} reviewers.")
    for p in rnd.reports:
        text = read(p)
        head = [l for l in text.splitlines() if l.strip()][:6]
        if head and head[0].lstrip("#>* ").startswith("NOT VERBATIM"):
            tell(f"{rnd.name(p)} is not word for word: {head[0].strip()}")
        elif any(NOT_WORD_FOR_WORD.search(l) for l in head):
            fail(f"{rnd.name(p)} says near its top that it is not the reviewer's own text. "
                 "Save the hand-back itself. If it is gone, begin the file with "
                 "`NOT VERBATIM:` and the reason.")
        if "Critical Files for Implementation" in text:
            tell(f"{rnd.name(p)} ends with a planning agent's section: the reviewer did not "
                 "run on the panel-reviewer type.")
    syn = [p for p in rnd.others if p.name.lower().startswith("synthesis")]
    if not syn:
        fail("no synthesis saved (a file named synthesis*.md).")
    else:
        heads = [l.lower() for l in read(syn[0]).splitlines() if HEADING.match(l)]
        missing = [name for name, rx in SECTIONS if not any(re.search(rx, h) for h in heads)]
        if missing:
            fail(f"{rnd.name(syn[0])} has no heading for: " + ", ".join(missing)
                 + ". A record form can add headings; it cannot drop one of the seven.")
    notes = any(p.name.lower().startswith("process") for p in rnd.others) or any(
        re.search(r"^\s*#+.*process notes", read(p), re.I | re.M) for p in rnd.others)
    if not notes:
        fail("no process notes saved (a file named process*.md, or a 'Process notes' heading).")
    if not any(read(p).count("Expected headline:") >= max(n, 3) for p in rnd.others):
        fail("the dispatch block is not saved. Add it now, as you posted it (dispatch.md).")


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("when", choices=["before", "after"])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--block", type=Path, help="the dispatch block, outside the folder")
    ap.add_argument("--pack", type=Path, help="the evidence pack, if not named evidence*.md")
    a = ap.parse_args()
    if not a.folder.is_dir():
        sys.exit(f"no folder at {a.folder}")
    rnd = Round(a.folder.resolve(), a.pack)
    before(rnd, a.block) if a.when == "before" else after(rnd)
    if OUT["fail"]:
        print(f"\n{a.when}: {OUT['fail']} to correct.")
        sys.exit(1)
    print(f"{a.when}: the form is in order. This does not judge the lenses or the synthesis.")


if __name__ == "__main__":
    main()
