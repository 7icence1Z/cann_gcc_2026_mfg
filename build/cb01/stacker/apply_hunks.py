# -*- coding: utf-8 -*-
"""Apply (or reverse) unified-diff hunks to a target file, preserving LF.

Usage:
    python -B apply_hunks.py <diff> <target> [--hunk N] [--reverse] [--dry-run]

* Hunks are located by exact context matching (old-side text), so line-number
  drift after earlier hunks is irrelevant -- no blind line-number pasting.
* old/new-side text is built from the diff body (context + '-'/'+' lines), so
  nothing is transcribed by hand.
* The target is written back with LF only (never CRLF).
"""
import json
import sys
from pathlib import Path


def parse_hunks(diff_path):
    raw = Path(diff_path).read_bytes().decode("utf-8")
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    hunks = []
    cur = None
    for ln in lines:
        if ln.startswith("@@"):
            if cur is not None:
                hunks.append(cur)
            head = ln
            fn = ""
            parts = ln.split("@@")
            if len(parts) >= 3:
                fn = parts[-1].strip()
            cur = {"header": head, "func": fn, "body": []}
        elif cur is not None:
            if ln.startswith("diff --git") or ln.startswith("index ") or ln.startswith("--- ") or ln.startswith("+++ "):
                hunks.append(cur)
                cur = None
                continue
            if ln.startswith("\\"):          # "\ No newline at end of file"
                continue
            if ln == "":
                # A truly empty line in a diff body is a context line with the
                # leading space stripped by some tools; git always emits " ".
                # Treat a bare empty line as end-of-body only if followed by a
                # new header -- handled by the loop above, so treat as context.
                cur["body"].append(" ")
            else:
                cur["body"].append(ln)
    if cur is not None:
        hunks.append(cur)
    return hunks


def sides(hunk):
    old_lines, new_lines = [], []
    ins = dele = ctx = 0
    for bl in hunk["body"]:
        tag, text = bl[0], bl[1:]
        if tag == " ":
            old_lines.append(text)
            new_lines.append(text)
            ctx += 1
        elif tag == "-":
            old_lines.append(text)
            dele += 1
        elif tag == "+":
            new_lines.append(text)
            ins += 1
        else:
            raise SystemExit("bad diff line tag %r in %s" % (tag, hunk["header"]))
    return "\n".join(old_lines), "\n".join(new_lines), ins, dele, ctx


def main():
    args = [a for a in sys.argv[1:]]
    flags = [a for a in args if a.startswith("--")]
    pos = [a for a in args if not a.startswith("--")]
    diff_path, target = pos[0], pos[1]
    reverse = "--reverse" in flags
    dry = "--dry-run" in flags
    only = None
    for f in flags:
        if f.startswith("--hunk="):
            only = int(f.split("=", 1)[1])

    hunks = parse_hunks(diff_path)
    text = Path(target).read_bytes().decode("utf-8")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    report = []
    applied = 0
    for idx, h in enumerate(hunks, 1):
        if only is not None and idx != only:
            continue
        old, new, ins, dele, ctx = sides(h)
        if reverse:
            old, new = new, old
            ins, dele = dele, ins
        need = old
        got = new
        if not need:
            raise SystemExit("hunk %d has empty old side (pure append) -- unsupported" % idx)
        n = text.count(need)
        if n != 1:
            raise SystemExit("hunk %d: old-side occurs %d times (want exactly 1); header=%s"
                             % (idx, n, h["header"]))
        text = text.replace(need, got, 1)
        applied += 1
        report.append({
            "hunk": idx,
            "func": h["func"],
            "header": h["header"],
            "inserted": ins,
            "deleted": dele,
            "context": ctx,
            "net_lines": ins - dele,
            "old_chars": len(need),
            "new_chars": len(got),
            "char_delta_utf8": len(got.encode("utf-8")) - len(need.encode("utf-8")),
        })

    if not text.endswith("\n"):
        text += "\n"

    if not dry:
        Path(target).write_bytes(text.encode("utf-8"))

    b = Path(target).read_bytes() if not dry else text.encode("utf-8")
    out = {
        "target": target,
        "reverse": reverse,
        "applied_hunks": applied,
        "bytes": len(b),
        "lines": b.count(b"\n"),
        "crlf": b.count(b"\r\n"),
        "hunks": report,
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
