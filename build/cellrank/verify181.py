# -*- coding: utf-8 -*-
"""cellrank/verify181 —— v181 的三件事：
  (1) 自写 numpy 参考先对 v115 验真（对齐 radius_ref 的 suffix-attrlocal-global-scan）；
  (2) 用同一份参考实现 v181 的规则（窗口左端按 px 反查），与 v181 内核输出逐元素对拍；
  (3) v115 vs v181 的 MD5：用例 1 拓扑（bx>=2, by=1, m<px[1]）必须全等，by>1 必须不等。
"""
import importlib.util
import io
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
SPEC = importlib.util.spec_from_file_location("ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ref)

PKG115 = os.path.join("ops", "radius", "v115-suffixlocal", "op_kernel", "radius.cpp")
PKG181 = os.path.join("ops", "radius", "v181-pxlookup", "op_kernel", "radius.cpp")


def searchsorted_right_minus1(ptr, x):
    """b = searchsorted(ptr, x, 'right') - 1，夹到 [0, len(ptr)-2]。"""
    b = int(np.searchsorted(ptr, x, side="right")) - 1
    if b < 0:
        b = 0
    if b > len(ptr) - 2:
        b = len(ptr) - 2
    return b


def golden_impl(x, y, px, py, r, k, ign, pxwin, bxeff=None, byeff=None):
    """v115 / v181 共用的规则；pxwin=True 时窗口左端按 px 反查（v181）。

    bxeff/byeff：hostsim 的 --io-case 模式走 G_SEG=0，把 a.bx = a.by = c.B = bx
    （见 tools/radius_hostsim.py L330-331、L674），所以与内核输出对拍时必须传
    bxeff = byeff = len(px)-1，否则参考与内核用的 by 不同、对拍必假失败。
    """
    n = x.shape[0]
    m = y.shape[0]
    bx = (len(px) - 1) if bxeff is None else int(bxeff)
    by = (len(py) - 1) if byeff is None else int(byeff)
    r2 = float(r) * float(r)
    out = np.full((2, m * k), -1, dtype=np.int64)

    def ss(ptr, x, nb):
        """b = searchsorted(ptr, x, 'right') - 1，夹到 [0, nb-1]（内核的 while 只能单调前进到 nb-1）。"""
        b = int(np.searchsorted(ptr, x, side="right")) - 1
        if b < 0:
            b = 0
        if b > nb - 1:
            b = nb - 1
        return b

    for i in range(m):
        b = ss(py, i, by) if by > 0 else 0
        yb = int(py[b]) if (bx > 1) else 0          # args_.seg = (bx > 1)
        if bx > 1:
            if b < bx:
                if pxwin:
                    bb = ss(px, i, bx) if bx > 0 else 0
                    xb = int(px[bb])
                else:
                    xb = int(px[b])
                xe = n
            else:
                xb, xe = 0, 0
        else:
            xb, xe = 0, n
        cnt = 0
        base = i * k
        for j in range(xb, xe):
            if cnt >= k:
                break
            dx = x[j] - y[i]
            d2 = float(np.dot(dx, dx))
            if d2 <= r2:
                if ign and (j - xb) == (i - yb):
                    continue
                out[0, base + cnt] = i
                out[1, base + cnt] = j
                cnt += 1
    return out


def run_kernel(kernel, case_path, out_path):
    cmd = [sys.executable, os.path.join(ROOT, "tools", "radius_hostsim.py"),
           "--io-case", case_path, "--io-out", out_path, "--io-bn", "1",
           "--keep", "--kernel", kernel]
    p = subprocess.run(cmd, capture_output=True)
    if not os.path.exists(out_path):
        raise SystemExit("hostsim failed: %s\n%s" % (p.stdout[-800:], p.stderr[-800:]))
    return out_path


def load_bin(path, m, k):
    """hostsim --io-out 是文本格式：第 1 行 E=M*K，第 2 行 row0，第 3 行 row1。"""
    with io.open(path, encoding="utf-8") as f:
        toks = f.read().split()
    e = int(toks[0])
    if e != m * k:
        raise SystemExit("E mismatch %d != %d" % (e, m * k))
    vals = np.array([int(t) for t in toks[1:]], dtype=np.int64)
    if vals.size != 2 * e:
        raise SystemExit("payload %d != %d" % (vals.size, 2 * e))
    return vals.reshape(2, e)


def mkmd5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest().upper()


def main():
    log = []
    ok = True

    # ---------- 用例集 ----------
    # C1 组：用例 1 的真机拓扑（bx>=2, by=1, m < px[1]）——v115 与 v181 必须全等
    c1 = [
        ("c1_0", dict(seed=991100, n=600, m=150, d=2, k=32, r=1.0, bx=2, by=1, ign=False)),
        ("c1_1", dict(seed=991101, n=900, m=150, d=2, k=32, r=1.0, bx=3, by=1, ign=False)),
        ("c1_2", dict(seed=991102, n=800, m=150, d=3, k=32, r=0.8, bx=4, by=1, ign=False)),
        ("c1_3", dict(seed=991103, n=600, m=150, d=2, k=32, r=1.0, bx=2, by=1, ign=True)),
        ("c1_4", dict(seed=991104, n=1000, m=90, d=2, k=16, r=0.5, bx=5, by=1, ign=False)),
    ]
    # SEN 组：by>1 且 bb 与 b 会分叉 —— v115 与 v181 必须不等
    sen = [
        ("sen_0", dict(seed=992300, n=40, m=20, d=2, k=4, r=0.5, bx=2, by=4, ign=False)),
        ("sen_1", dict(seed=992301, n=600, m=600, d=2, k=8, r=0.3, bx=2, by=4, ign=False)),
    ]

    for tag, s in c1 + sen:
        c = ref.gen_case(seed=s["seed"], n=s["n"], m=s["m"], d=s["d"], k=s["k"], r=s["r"],
                         bx=s["bx"], by=s["by"], ignore_same=s["ign"], dtype="f32")
        p = os.path.join(HERE, "%s.json" % tag)
        ref.dump_case(c, p)
        s["_path"] = p
        s["_case"] = c

    log.append("# v181 验证（自写 numpy 参考 + 内核 MD5）\n")
    log.append("生成：`python build/cellrank/verify181.py`\n")

    # ---------- (1) 自写参考对 v115 验真 ----------
    log.append("\n## 1 自写 numpy 参考先对 v115 的矩阵格验真\n")
    log.append("\n参考规则 = v115 内核规则；对照 `radius_ref.golden(case, 'suffix-attrlocal-global-scan')`。\n\n")
    log.append("| 用例 | 拓扑 | 参考 vs 矩阵格 |\n|---|---|---|\n")
    for tag, s in c1 + sen:
        c = s["_case"]
        x = np.asarray(c.x, dtype=np.float32)
        y = np.asarray(c.y, dtype=np.float32)
        px = np.asarray(c.ptr_x, dtype=np.int64)
        py = np.asarray(c.ptr_y, dtype=np.int64)
        mine = golden_impl(x, y, px, py, s["r"], s["k"], s["ign"], pxwin=False)
        theirs = np.asarray(ref.golden(c, "suffix-attrlocal-global-scan"), dtype=np.int64)
        same = int((mine == theirs).sum())
        tot = mine.size
        verdict = "全等" if same == tot else "错 %d" % (tot - same)
        if same != tot:
            ok = False
        log.append("| %s | bx=%d by=%d n=%d m=%d | **%s** (%d/%d) |\n"
                   % (tag, s["bx"], s["by"], s["n"], s["m"], verdict, same, tot))

    # ---------- (2) v181 内核 vs 自写参考（pxwin=True） ----------
    log.append("\n## 2 v181 内核 vs 自写参考（pxwin=True）\n")
    log.append("\n证明「内核确实按 spec 实现了 px 反查」，而不是写坏了。\n\n")
    log.append("| 用例 | 内核 vs 参考 | 与 v115 输出 |\n|---|---|---|\n")
    for tag, s in c1 + sen:
        c = s["_case"]
        x = np.asarray(c.x, dtype=np.float32)
        y = np.asarray(c.y, dtype=np.float32)
        px = np.asarray(c.ptr_x, dtype=np.int64)
        py = np.asarray(c.ptr_y, dtype=np.int64)
        # 内核侧走 G_SEG=0 口径：a.bx = a.by = c.B = len(px)-1
        want = golden_impl(x, y, px, py, s["r"], s["k"], s["ign"], pxwin=True,
                           bxeff=len(px) - 1, byeff=len(px) - 1)
        b181 = run_kernel(PKG181, s["_path"], os.path.join(HERE, "k181_%s.bin" % tag))
        got = load_bin(b181, s["m"], s["k"])
        same = int((want == got).sum())
        tot = want.size
        if same != tot:
            ok = False
            verdict = "**错 %d**" % (tot - same)
        else:
            verdict = "全等"
        b115 = run_kernel(PKG115, s["_path"], os.path.join(HERE, "k115_%s.bin" % tag))
        rel = "IDENTICAL" if mkmd5(b115) == mkmd5(b181) else "DIFFER"
        log.append("| %s | **%s** (%d/%d) | %s |\n" % (tag, verdict, same, tot, rel))

    # ---------- (3) MD5 汇总 ----------
    log.append("\n## 3 v115 vs v181 的 MD5（用例 1 拓扑必须全等，by>1 必须不等）\n")
    log.append("\n| 用例 | 拓扑 | v115 MD5 | v181 MD5 | 判定 |\n|---|---|---|---|---|\n")
    verdicts = []
    for tag, s in c1 + sen:
        h1 = mkmd5(os.path.join(HERE, "k115_%s.bin" % tag))
        h2 = mkmd5(os.path.join(HERE, "k181_%s.bin" % tag))
        if tag.startswith("c1"):
            want_rel = "IDENTICAL"
        else:
            want_rel = "DIFFER"
        got_rel = "IDENTICAL" if h1 == h2 else "DIFFER"
        good = (want_rel == got_rel)
        if not good:
            ok = False
        verdicts.append((tag, got_rel, good))
        log.append("| %s | bx=%d by=%d m=%d px[1]=%d | `%s` | `%s` | %s %s |\n"
                   % (tag, s["bx"], s["by"], s["m"],
                      int(np.asarray(s["_case"].ptr_x)[1]), h1, h2,
                      got_rel, "✓" if good else "✗ 与预期不符"))

    txt = "".join(log)
    txt += "\n**总判定：%s**\n" % ("全部符合预期" if ok else "有不符合预期项，见上表 ✗")
    io.open(os.path.join(HERE, "verify181.md"), "w", encoding="utf-8", newline="\n").write(txt)
    print(txt)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
