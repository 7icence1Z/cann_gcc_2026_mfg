# [v2609-c3fast] 唯一变量：CSR 两道 `m` 下界 512 → 128（仅 `!kW` 档）
#   host  op_host/radius.cpp   L107   (m >= (kW_h ? 1024 : 512))  -> 128
#   kern  op_kernel/radius.cpp L4411  if (a.m < (kW ? 1024 : 512)) -> 128
# 为什么：判题 c3 的 m = 346（v2337-shape-ruler-m 判题实测）< 512 ⇒ 现网 CSR 臂对 c3 **从未执行**
#   （全仓所有包的这两道门都是 512，逐包核过）。放 128 后 c3 进 `RadiusGlobalCSR<2,true>`。
# 合法性：只多打开 m∈[128,512) ∧ n>=4096 ∧ !seg ∧ bn==40 ∧ D==2 ∧ k∈[16,64] ∧ k%8==0 这一格；
#   判题侧只有 c3 落在这个格子（c6 被 n<4096 挡，µs 四格 bn!=40，c2/c8 seg）。
import io
import sys

ROOT = "ops/radius/v2609-c3fast/"
EDITS = [
    (ROOT + "op_host/radius.cpp",
     "(m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&",
     "(m >= (kW_h ? 1024 : 128)) && (m <= 131072) &&"),
    (ROOT + "op_kernel/radius.cpp",
     "    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }",
     "    if (a.m < (kW ? (int64_t)1024 : (int64_t)128)) { return false; }"),
]


def main():
    for path, old, new in EDITS:
        t = io.open(path, encoding="utf-8", newline="").read()
        n = t.count(old)
        if n != 1:
            raise SystemExit("%s: anchor hits %d (expect 1)" % (path, n))
        if b"\r\n" in t.encode("utf-8"):
            raise SystemExit("%s: CRLF found" % path)
        t = t.replace(old, new)
        io.open(path, "w", encoding="utf-8", newline="\n").write(t)
        print("PATCH %s  (%d -> %d B)" % (path, len(old), len(new)))
    tot = 0
    import os
    for dp, _, fs in os.walk(ROOT.rstrip("/")):
        for f in fs:
            tot += os.path.getsize(os.path.join(dp, f))
    print("TOTAL %d B" % tot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
