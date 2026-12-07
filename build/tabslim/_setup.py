# -*- coding: utf-8 -*-
"""v593-tabvec 真机驱动脚手架：把 build/v572_verify/stage572.py 改造成两臂（p574 基线 / p593 本包）。

只新增 build/tabslim/** 下的文件；不改任何既有脚本。
    python -X utf8 -B build/tabslim/_setup.py all
"""
import io
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent

STAGE_SRC = ROOT / "build" / "v572_verify" / "stage572.py"
STAGE_DST = HERE / "stage.py"


def do_stage():
    s = io.open(STAGE_SRC, encoding="utf-8", newline="").read()
    print("  src bytes=%d  CRLF=%d  LF=%d" % (len(s), s.count("\r\n"), s.count("\n")))

    def sub1(pat, rep, tag):
        nonlocal s
        s2, n = re.subn(pat, rep, s, count=1)
        print("  %-28s hits=%d" % (tag, n))
        assert n == 1, (tag, pat)
        s = s2

    sub1(r'REM = "/workspace/dsh/wr/v572"', 'REM = "/workspace/dsh/wr/tabslim"', "REM")
    sub1(r'"p572": HERE / "pkg572",',
         '"p574": ROOT / "ops/radius/v574-reblood536",', "PKG p574")
    sub1(r'"p572f": HERE / "pkg572f",',
         '"p593": ROOT / "ops/radius/v593-tabvec",', "PKG p593")
    sub1(r'[ \t]*"p572g"[^\n]*\r?\n', '', "del p572g")
    sub1(r'[ \t]*"p550": ROOT / "ops/radius/v550-seghalf",[ \t]*\r?\n', '', "del p550")
    sub1(r'FILES = \{[^\n]*\}', 'FILES = {"p574": PKG_FILES, "p593": PKG_FILES}', "FILES")
    sub1(r'I=%\(REM\)s/p550/install/vendors/custom',
         'I=%(REM)s/p574/install/vendors/custom', "COMP base tree")
    sub1(r'\$\{4:-p550,p572\}', '${4:-p574,p593}', "default arms (pair)")
    sub1(r'%s/p550/run\.sh', '%s/p574/run.sh', "pair run.sh path")
    sub1(r'%s/p550/perf\.sh', '%s/p574/perf.sh', "perf.sh path")
    s2, n = re.subn(r'\$\{4:-p550,p572\}', '${4:-p574,p593}', s)
    s = s2
    s2, n2 = re.subn(r'"p550 p572"', '"p574 p593"', s)
    s = s2
    print("  extra defaults replaced: %d / %d" % (n, n2))
    io.open(STAGE_DST, "w", encoding="utf-8", newline="").write(s)
    print("wrote %s  %d B" % (STAGE_DST, len(s)))


MKFX_ANCHOR = '    "F10": dict(m=20, K=16, n=1024, D=2, bx=2, by=2, dt="fp32", fill=0.12125, ign=1),'

MKFX_ADD = (
    "\n    # ---- [v593] 判题 8 格的同形夹具（m/K/n/D/bx/by 按 AGENTS/specialize 反解；\n"
    "    #      fill = c1 的实测填充率 0.12125，与 F1-F10 同源口径）----\n"
    '    "J1": dict(m=75,  K=32, n=1025, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),\n'
    '    "J7": dict(m=75,  K=32, n=1025, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),\n'
    '    "J8": dict(m=20,  K=8,  n=1025, D=2, bx=1, by=2, dt="fp16", fill=0.12125, ign=0),\n'
    '    "J3": dict(m=400, K=64, n=2049, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),'
)


def do_mkfx():
    p = HERE / "mkfx.py"
    s = io.open(p, encoding="utf-8", newline="").read()
    if '"J1"' in s:
        print("mkfx.py 已含 J1，跳过")
        return
    assert s.count(MKFX_ANCHOR) == 1
    s = s.replace(MKFX_ANCHOR, MKFX_ANCHOR + MKFX_ADD)
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    print("mkfx.py 已加 J1/J7/J8/J3")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    op = sys.argv[1] if len(sys.argv) > 1 else "all"
    if op in ("stage", "all"):
        do_stage()
    if op in ("mkfx", "all"):
        do_mkfx()
