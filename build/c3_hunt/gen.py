# -*- coding: utf-8 -*-
"""c3_hunt 数据与形状表生成器（本机跑，产物上传到远端 ab/c3data 与 ab/c3shapes）。

    python -X utf8 -B build/c3_hunt/gen.py data
    python -X utf8 -B build/c3_hunt/gen.py shapes <grid>

数据约定（与 sweep.cpp 一致）：
  x2f32/x2f16 长度 = N2 * 2 个元素；x3f32/x3f16 长度 = N3 * 3；y 同理 M 行。
  远端 sweep 会按更大尺寸 malloc 并零填充，**只要 n <= N2/N3、m <= M 就不会读到填充**。
"""
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
N2 = 65536      # D=2 点数上限（c4 反查要 n=65536）
N3 = 65536      # D=3 点数上限（c5 的 n 落在 [57344,65536)）
M = 4096        # 查询数上限

HITS = {        # name -> 目标平均命中数（= 每查询命中点个数）
    "h8": 8,        # c1 型填充率（0.12125*64 ≈ 8）
    "h64": 64,      # K=64 满密度边界（c3 的 "K 满"）
    "h256": 256,    # 强饱和
}


def rad(D, n, H):
    """半径反解：单位体积内的平均命中数 = H。"""
    if D == 2:
        return float(np.sqrt(H / (np.pi * n)))
    return float(np.cbrt(3.0 * H / (4.0 * np.pi * n)))


def Hfrom(D, n, r):
    """正解：给定 r 与 n，该半径下的平均命中数 ⇒ 喂给 rad() 能原样还原 r。"""
    if D == 2:
        return float(np.pi * r * r * n)
    return float((4.0 / 3.0) * np.pi * r ** 3 * n)


def mkdata():
    d = HERE / "data"
    d.mkdir(parents=True, exist_ok=True)
    rs = np.random.RandomState(20261122)
    x2 = rs.rand(N2, 2).astype(np.float32)
    x3 = rs.rand(N3, 3).astype(np.float32)
    y2 = rs.rand(M, 2).astype(np.float32)
    y3 = rs.rand(M, 3).astype(np.float32)
    for nm, arr in [("x2f32", x2), ("x3f32", x3), ("y2f32", y2), ("y3f32", y3)]:
        arr.tofile(str(d / (nm + ".bin")))
    for nm, arr in [("x2f16", x2), ("x3f16", x3), ("y2f16", y2), ("y3f16", y3)]:
        arr.astype(np.float16).tofile(str(d / (nm + ".bin")))
    tot = sum(p.stat().st_size for p in d.glob("*.bin"))
    print("DATA ok  N2=%d N3=%d M=%d  bytes=%d" % (N2, N3, M, tot))


def write(shapes, grid):
    d = HERE / "shapes"
    d.mkdir(parents=True, exist_ok=True)
    p = d / (grid + ".txt")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("# name m K n D dtype r reps\n")
        for (name, m, K, n, D, dt, H) in shapes:
            f.write("%s\t%d\t%d\t%d\t%d\t%s\t%.8f\t30\n" % (name, m, K, n, D, dt, rad(D, n, H)))
    print("SHAPES %s -> %d 形状" % (p, len(shapes)))


def main(argv):
    if argv[0] == "data":
        mkdata()
        return 0
    grid = argv[1]
    S = []
    R0 = 0.097699      # fx_c1n1024 / fx_c4like / fx_c5like 一直用的是这个半径
    if grid == "cal":
        # 仪器标定：c1/c7 形状 = m=75 K=32 n=1024 D=3（本地 fx_c1n1024/fx_c7n1024 就是这么造的）
        #   v550 台上 c1=17.603 / c7=13.044 ⇒ µs 格本地读不出绝对值（已知），只作下限参照
        S.append(("CAL_c1_75_32_1024_D3f32", 75, 32, 1024, 3, "fp32", Hfrom(3, 1024, R0)))
        S.append(("CAL_c7_75_32_1024_D3f16", 75, 32, 1024, 3, "fp16", Hfrom(3, 1024, R0)))
        S.append(("CAL_c4like_4096_64_16384_D2f32", 4096, 64, 16384, 2, "fp32", Hfrom(2, 16384, R0)))
        S.append(("CAL_c5like_4096_64_16384_D3f16", 4096, 64, 16384, 3, "fp16", Hfrom(3, 16384, R0)))
        for m in (20, 200, 800):
            S.append(("CAL_c1m%d" % m, m, 32, 1024, 3, "fp32", Hfrom(3, 1024, R0)))
    if grid == "cal2":
        # **仪器判决实验**：若本地 device event 与台上同口径，那么把已知台上值的 ms 格
        # 用不同 (m,n) 反查到 1328.6 (c4) / 926.6 (c5) / 418.4 (c6) 上，读数应自洽且唯一。
        for n in (32768, 65536, 98304, 131072):
            S.append(("C4probe_D2f32_m4096_n%d" % n, 4096, 64, n, 2, "fp32", Hfrom(2, n, R0)))
        for m in (1024, 2048, 4096):
            S.append(("C4probe_D2f32_m%d_n65536" % m, m, 64, 65536, 2, "fp32", Hfrom(2, 65536, R0)))
        for n in (16384, 25700, 32768, 57344, 65536):
            S.append(("C5probe_D3f16_m4096_n%d" % n, 4096, 64, n, 3, "fp16", Hfrom(3, n, R0)))
        for m in (1024, 2048):
            S.append(("C5probe_D3f16_m%d_n32768" % m, m, 64, 32768, 3, "fp16", Hfrom(3, 32768, R0)))
    if grid in ("a", "all"):
        # fp16 D=2 K=64、K 满密度（H=64），m × n 网格
        for m in (75, 200, 800, 2000, 4096):
            for n in (4096, 16384, 20480):
                S.append(("D2f16_m%d_n%d_h64" % (m, n), m, 64, n, 2, "fp16", HITS["h64"]))
        for m in (800, 2000, 4096):
            for h in ("h8", "h256"):
                S.append(("D2f16_m%d_n16384_%s" % (m, h), m, 64, 16384, 2, "fp16", HITS[h]))
        for m in (2000, 4096):
            for n in (16384, 57344):
                S.append(("D3f16_m%d_n%d_h64" % (m, n), m, 64, n, 3, "fp16", HITS["h64"]))
        for n in (16384, 57344):
            S.append(("D3f16_m2000_n%d_h256" % n, 2000, 64, n, 3, "fp16", HITS["h256"]))
    if grid == "c3fine":
        # c3 反查细网：fp16 D=2 K=64，n 锁 v534 区间内两点，m 细扫；命中密度两档
        for H, tag in ((64, "h64"), (256, "h256")):
            for m in (200, 400, 600, 800, 1000, 1200):
                for n in (16384, 20480):
                    S.append(("C3_%s_m%d_n%d" % (tag, m, n), m, 64, n, 2, "fp16", H))
    if grid == "prof":
        # §B 四臂剖面：同一个 (m,K,D,dtype,r)，n 只差 0..5 用来选臂（工作量差 < 0.04%）
        for m in (800, 1210, 2000):
            for d in (0, 1, 2, 3, 4, 5):
                n = 16384 + d
                S.append(("PR_m%d_arm%d" % (m, d), m, 64, n, 2, "fp16", Hfrom(2, 16384, 0.0705)))
        # 写端强弱对照：强饱和（h256→更多块早退）与边缘饱和各来一个 m
        for m in (1210,):
            for d in (0, 3):
                n = 20480 + d
                S.append(("PR_n20_m%d_arm%d" % (m, d), m, 64, n, 2, "fp16", Hfrom(2, 20480, 0.0705)))
    if grid == "prof2":
        # 第二轮：扫描段内部归因（6=算术×2 / 7=掩码压实×2 / 8=删 V→V 屏障A / 9=删 V→V 屏障B）
        for m in (800, 1210):
            for d in (3, 6, 7, 8, 9):
                n = 16384 + d
                S.append(("P2_m%d_arm%d" % (m, d), m, 64, n, 2, "fp16", Hfrom(2, 16384, 0.0705)))
        # 屏障在「密度更高」时的占比（饱和更快，per-pair 更少）
        for m in (1210,):
            for d in (3, 8, 9):
                n = 16384 + d
                S.append(("P2_h1k_m%d_arm%d" % (m, d), m, 64, n, 2, "fp16", Hfrom(2, 16384, 0.155)))
    if grid == "prof3":
        # 第三轮：逐命中标量取出段（arm3 底座 / arm10 不写槽 / arm11 连 sel 都不读）
        for m in (800, 1210):
            for d in (3, 10, 11):
                n = 16384 + d
                S.append(("P3_m%d_arm%d" % (m, d), m, 64, n, 2, "fp16", Hfrom(2, 16384, 0.0705)))
    if grid == "b":
        for m in (1200, 2000):
            for n in (16384, 20480):
                S.append(("B_m%d_n%d_h64" % (m, n), m, 64, n, 2, "fp16", HITS["h64"]))
                S.append(("B_m%d_n%d_h256" % (m, n), m, 64, n, 2, "fp16", HITS["h256"]))
    if not S:
        raise SystemExit("unknown grid %s" % grid)
    write(S, grid)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
