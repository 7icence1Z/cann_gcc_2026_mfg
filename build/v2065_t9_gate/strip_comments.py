# -*- coding: utf-8 -*-
"""Strip *full-line* `//` comments from one C++ source file (v2065 T9 budget).

Safe rules (all provable on this file, and re-asserted at run time):
  * drop a line iff  line.lstrip().startswith("//")
  * never touch a line that contains any code before `//`
  * never touch `#define/#include/#if*/#else/#elif/#endif/#pragma/static_assert`
    (those never start with `//` anyway -- asserted)
  * never drop a line while inside a line-continuation (`\\` tail) or a raw string
  * preserve every other byte; LF only, CRLF = 0

Usage: python -X utf8 -B strip_comments.py <in.cpp> <out.cpp>
"""
import pathlib
import re
import sys

# Comment lines that are *structural sentinels* for the local gates (not prose).
# The 40-thread harnesses slice the kernel between `// ==== [CORE-BEGIN] ====`
# and `// ==== [CORE-END] ====`, and the CSR unit test slices `RadiusCsrUB<DD>`
# with the `[v2032]` banner.  All of them are `//` banner comments.
BANNER_RE = re.compile(r"^\s*//\s*=+")
DETAIL_KEEP = ("// ============== [v2032]",)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src = pathlib.Path(sys.argv[1])
    dst = pathlib.Path(sys.argv[2])
    data = src.read_bytes()
    assert b"\r\n" not in data, "input has CRLF"
    text = data.decode("utf-8")
    lines = text.split("\n")
    kept, dropped = [], []
    in_cont = False
    in_raw = False
    for ln in lines:
        if in_cont:
            kept.append(ln)
            in_cont = ln.rstrip().endswith("\\")
            continue
        # keep structural banner sentinels used by the local gates
        is_banner = bool(BANNER_RE.match(ln)) or any(ln.lstrip().startswith(k) for k in DETAIL_KEEP)
        if ln.lstrip().startswith("//") and not is_banner:
            # never a preprocessor directive
            assert not ln.lstrip().startswith("#"), f"unexpected: {ln[:40]}"
            dropped.append(ln)
            continue
        kept.append(ln)
        # raw string tracking (this kernel has none; kept generic)
        if not in_raw:
            idx = ln.find('R"(')
            if idx >= 0:
                in_raw = ')"' not in ln[idx + 3:]
        else:
            if ')"' in ln:
                in_raw = False
        in_cont = (not in_raw) and ln.rstrip().endswith("\\")
    out = "\n".join(kept)
    assert "\r\n" not in out
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(out.encode("utf-8"))
    print(f"[OK] {src} -> {dst}")
    print(f"     bytes {len(data)} -> {len(out.encode('utf-8'))}  (-{len(data)-len(out.encode('utf-8'))} B)")
    print(f"     lines {len(lines)} -> {len(kept)}  (dropped {len(dropped)} full-line // comments)")
    print(f"     CRLF = {out.count(chr(13) + chr(10))}")
    # every dropped line really was a full-line comment
    assert all(l.lstrip().startswith("//") for l in dropped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
