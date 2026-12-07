# -*- coding: utf-8 -*-
"""从 v2346-vsprice 派生 v2347-lat4：把单链注入换成 4 条独立链交错发射，用于判定
"依赖延迟能否被独立链遮住"。UB 足迹与 v2346 完全一致（字节 1024..2047 共 1 KB）。"""
import io, os, sys, shutil, hashlib

SRC = "ops/radius/v2346-vsprice"
DST = "ops/radius/v2347-lat4"

KERNEL_NEW = '''    constexpr uint32_t VC_K = 64u;   // 轮数（编译期常量，不走 tiling）
    constexpr uint32_t VC_D = 6u;    // 每条链的依赖深度，对齐 v2335 平方距离链的 6 条
    if constexpr (SMALL_US) {
        //   4 份**互不依赖**的 64-float 缓冲，字节偏移 1024/1280/1536/1792
        //   ⇒ 总足迹 1024..2047 = 1 KB，与 `v2346-vsprice` 单缓冲**完全一致**（零新增 UB 风险）。
        LocalTensor<float> vcB0(TPosition::VECCALC, 1024u,  64u);
        LocalTensor<float> vcB1(TPosition::VECCALC, 1280u,  64u);
        LocalTensor<float> vcB2(TPosition::VECCALC, 1536u,  64u);
        LocalTensor<float> vcB3(TPosition::VECCALC, 1792u,  64u);
        Duplicate(vcB0, 0.0f, 64u);
        Duplicate(vcB1, 0.0f, 64u);
        Duplicate(vcB2, 0.0f, 64u);
        Duplicate(vcB3, 0.0f, 64u);
        PipeBarrier<PIPE_V>();
        float vcAcc = 0.0f;
        for (uint32_t vcI = 0u; vcI < VC_K; ++vcI) {
            for (uint32_t vcJ = 0u; vcJ < VC_D; ++vcJ) {
                //   四条的**第 vcJ 层**互不依赖（不同 buffer、只依赖自己上一轮）
                //   ⇒ 若硬件能重叠，这 4 条应并行在飞；若不能，就是 4× 串行延迟。
                Adds(vcB0, vcB0, 1.0f, 64u);
                Adds(vcB1, vcB1, 1.0f, 64u);
                Adds(vcB2, vcB2, 1.0f, 64u);
                Adds(vcB3, vcB3, 1.0f, 64u);
            }
            SetFlag<HardEvent::V_S>(0);              // 每轮只 1 次 V→S（不是 4 次）
            WaitFlag<HardEvent::V_S>(0);
            vcAcc += vcB0.GetValue(0u);
            vcAcc += vcB1.GetValue(0u);
            vcAcc += vcB2.GetValue(0u);
            vcAcc += vcB3.GetValue(0u);
        }
        //   vcAcc 的精确值 = 4 × Σ_{r=0..VC_K-1} 6(r+1) = 24 × VC_K(VC_K+1)/2 = 49 920（VC_K=64）
        //   整数且 < 2^24 ⇒ fp32 全程精确，恒不等于守卫值 ⇒ 永假守卫成立，整段不可折叠。
        if (vcAcc == -987654321.0f) { reinterpret_cast<__gm__ int64_t *>(out)[0] = -777777LL; }
    }
'''


def md5(b):
    return hashlib.md5(b).hexdigest()


if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print("[copy] %s -> %s" % (SRC, DST))
else:
    # 只重置两个会变的文件
    shutil.copyfile(os.path.join(SRC, "op_kernel", "radius.cpp"),
                    os.path.join(DST, "op_kernel", "radius.cpp"))
    print("[reset] kernel from src")

kp = os.path.join(DST, "op_kernel", "radius.cpp")
raw = io.open(kp, "rb").read()
if b"\r\n" in raw:
    sys.exit("REFUSE CRLF source")
txt = raw.decode("utf-8")
L = txt.split("\n")

j0 = None
for i, l in enumerate(L):
    if "constexpr uint32_t VC_K = 256u;" in l:
        j0 = i
        break
if j0 is None:
    sys.exit("MARKER VC_K not found")

# 右端点：下一条 `if constexpr (SMALL_US)`（薄路径主循环的开头），不含它。
# ⚠️ 不能用「第一个 strip()=='}'」——那会停在 `for` 循环的右括号上，
#    把 `if constexpr` 的收尾与守卫行留在块外 ⇒ 真机 `use of undeclared identifier 'vcAcc'`（v2347 第一发就是这样炸的）。
j1 = None
_m = [i for i in range(j0 + 1, len(L))
      if L[i].strip().startswith("if constexpr (SMALL_US)")]
# 第 1 个匹配是 v2346 注入段自己的 `if constexpr (SMALL_US) {`，
# 第 2 个才是薄路径主循环的开头 ⇒ 必须跳过第 1 个，否则两段注入会一起跑。
if len(_m) < 2:
    sys.exit("need >=2 'if constexpr (SMALL_US)'; got %d" % len(_m))
j1 = _m[1]

print("[span] L%d..L%d  (%d lines)  first=%r  stop_before=%r"
      % (j0 + 1, j1, j1 - j0, L[j0].strip()[:60], L[j1].strip()[:60]))
for k in range(max(j0, j1 - 6), j1):
    print("   tail| %5d| %s" % (k + 1, L[k].rstrip()[:120]))

new = L[:j0] + KERNEL_NEW.rstrip("\n").split("\n") + L[j1:]   # ⚠️ L[j1:] 不是 L[j1+1:]：j1 那行是主路径的 `if constexpr (SMALL_US) {`，必须留下
out = "\n".join(new)
if "\ufffd" in out:
    sys.exit("REFUSE fffd")
io.open(kp, "w", encoding="utf-8", newline="\n").write(out)

# ---- 体检 ----
for rel in ["op_kernel/radius.cpp", "op_host/radius.cpp",
            "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
    p = os.path.join(DST, rel)
    b = io.open(p, "rb").read()
    t = b.decode("utf-8")
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"]
    print("%-32s %8d  md5=%s  crlf=%d bom=%s fffd=%s ctrl=%s"
          % (rel, len(b), md5(b), b.count(b"\r\n"),
             b[:3] == b"\xef\xbb\xbf", "\ufffd" in t, ctrl))

# ---- 与 v2335 的 diff 摘要 ----
import difflib
a = io.open("ops/radius/v2335-us4-fma/op_kernel/radius.cpp", encoding="utf-8", newline="").read().split("\n")
b = io.open(kp, encoding="utf-8", newline="").read().split("\n")
d = list(difflib.unified_diff(a, b, lineterm="", n=0))
plus = sum(1 for x in d if x.startswith("+") and not x.startswith("+++"))
minus = sum(1 for x in d if x.startswith("-") and not x.startswith("---"))
print("[diff vs v2335] plus=%d minus=%d  (v2335=%d lines, v2347=%d lines)" % (plus, minus, len(a), len(b)))
