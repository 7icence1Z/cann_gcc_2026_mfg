# -*- coding: utf-8 -*-
"""devlab1: 解析 c1 B 梯日志 + 用 host 同式复算每核 nq，做 Σnq==m 与闸门对照。"""
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / "build" / "devlab1_pull" / "c1_ladder.log"
M, K = 75, 32


def expect_b_nq(B):
    """host L6009-6011 同式：q0 = floor(m*bid/bn), q1 = floor(m*(bid+1)/bn)。"""
    out = []
    for bid in range(B):
        q0 = (M * bid) // B
        q1 = (M * (bid + 1)) // B
        out.append(q1 - q0)
    return out


def gate(B):
    """入口闸：kAli=false ⇒ nq<=16 && nq*K<=1024；薄路径内：kk8==kk ⇒ nq<=16。"""
    nqs = expect_b_nq(B)
    ok = [1 if (n <= 16 and n * K <= 1024) else 0 for n in nqs]
    return nqs, ok


def parse(path):
    rows = []
    cur = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        mt = re.match(r"^=+ B=(\d+)$", s)
        if mt:
            cur = {"B": int(mt.group(1))}
            rows.append(cur)
            continue
        if cur is None:
            continue
        if s.startswith("RUN "):
            cur["verify"] = s.split("verify=")[1].split()[0]
        elif s.startswith("TIMING"):
            for k in ("median", "min", "mean", "max"):
                mm = re.search(k + r"=([0-9.]+)", s)
                if mm:
                    cur[k] = float(mm.group(1))
            mm = re.search(r"n=(\d+)", s)
            if mm:
                cur["n"] = int(mm.group(1))
        elif s.startswith("DBGSUM"):
            for k in ("bn", "sumnq", "okEnt", "hit"):
                mm = re.search(k + r"=(\d+)", s)
                if mm:
                    cur[k] = int(mm.group(1))
            mm = re.search(r"st9=(\d+)", s)
            cur["st9"] = int(mm.group(1)) if mm else 0
            mm = re.search(r"st0=(\d+)", s)
            cur["st0"] = int(mm.group(1)) if mm else 0
        elif s.startswith("DBGPERM"):
            pc = {}
            for tok in s.split()[1:]:
                c, v = tok.split(":")
                st, nq = v.split("/")
                pc[int(c)] = (int(st), int(nq))
            cur["percore"] = pc
    return rows


def main():
    rows = parse(LOG)
    print("| B | nq_max | 期望薄路径核数 | 实测 st9 | 实测 st0 | Σnq | m | median[910B2] | min[910B2] | verify |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        B = r["B"]
        nqs, ok = gate(B)
        thin = sum(ok)
        print("| %d | %d | %d/%d | %s | %s | %s | %d | %s | %s | %s |" % (
            B, max(nqs), thin, B,
            r.get("st9", "-"), r.get("st0", "-"), r.get("sumnq", "-"), M,
            r.get("median", "-"), r.get("min", "-"), r.get("verify", "?")))
    print()
    print("== 每核 nq 对照（实测 vs host 同式复算）==")
    for r in rows:
        B = r["B"]
        if "percore" not in r:
            print("  B=%-2d  无 per-core 探针记录（读回丢失）" % B)
            continue
        nqs, _ = gate(B)
        bad = [(c, v, nqs[c]) for c, v in sorted(r["percore"].items())
               if c < B and v[1] != nqs[c]]
        print("  B=%-2d  实测Σ=%s 期望Σ=%d  不符核=%s" % (
            B, r.get("sumnq", "-"), sum(nqs), bad if bad else "无"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
