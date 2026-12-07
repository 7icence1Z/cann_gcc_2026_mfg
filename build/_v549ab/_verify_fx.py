# -*- coding: utf-8 -*-
"""夹具**完整性**核对：本地 md5 vs 真机上 md5，逐文件、逐夹具。

为什么必须做：`ab2.put()` 会把**文本**里的 `\\r\\n` 规整成 `\\n`（给脚本用的），
但它对**二进制**也照做 ⇒ 任何含 `0D 0A` 字节对的 `ref.bin` / `x.bin` 会被**悄悄削掉字节**，
真机上比的是**被改过的 golden**，于是"内核有 mismatch"其实是**夹具坏了**。
（2026-11-22 真实踩到：`c3o950thin/ref.bin` 972800 B ⇒ 远端 972799 B，10/10 发稳定报 17041 mismatch。）

    python -X utf8 -B build/_v549ab/_verify_fx.py            # 查全部已上机夹具
"""
import hashlib
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
R = ab2.REM

FILES = ab2.FILES
FX = sorted(p.name for p in (HERE / "fx").iterdir() if p.is_dir() and p.name.startswith("c3"))

bad = []
for fx in FX:
    for f in FILES:
        lp = HERE / "fx" / fx / f
        if not lp.exists():
            print("  %-28s %-9s LOCAL MISSING" % (fx, f))
            continue
        want = hashlib.md5(lp.read_bytes()).hexdigest()
        r = ab2.sh("md5sum %s/fx_%s/%s" % (R, fx, f), 120)
        got = ""
        for line in (r.get("out") or "").splitlines():
            if f in line and len(line.split()) >= 1:
                got = line.split()[0]
        state = "OK " if got == want else "BAD"
        if got != want:
            bad.append((fx, f, want, got))
        print("  %s %-28s %-9s local=%s remote=%s" % (state, fx, f, want[:12], (got or "MISSING")[:12]))

print()
if bad:
    print("!! %d 个文件不一致：" % len(bad))
    for fx, f, w, g in bad:
        print("   %s/%s local=%s remote=%s" % (fx, f, w, g))
else:
    print("== 全部一致 ==")
