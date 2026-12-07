# -*- coding: utf-8 -*-
"""从 v648（纪录 32.61）造 4 只**零或负体积增长**的单变量包（今晚规律：加代码必负）。

  v655-sg8k   : `segGate` 阈值 4096 → 8192（纯常量，0 字节）
  v656-sg2k   : `segGate` 阈值 4096 → 2048（纯常量，0 字节）
  v657-qm256  : `QM = GRID_QMAX` 512 → 256（纯常量，UB 只减不增）
  v658-mk64   : 段门掩码读从 `uint32` 视图改成 `int64` 视图（每对读次数 64→32，负字节）
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
OLD = "3C07DBB271F83C47E8C01EF950782F44"


def fresh(name):
    dst = os.path.join("ops", "radius", name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    notes = os.path.join(dst, "NOTES.md")
    if os.path.exists(notes):
        os.remove(notes)
    k = os.path.join(dst, r"op_kernel\radius.cpp")
    b = io.open(k, "rb").read()
    assert hashlib.md5(b).hexdigest().upper() == OLD, name
    s = io.open(k, encoding="utf-8", newline="").read()
    assert "\r" not in s
    return dst, k, s, b


def save(k, s, b, tag):
    assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
    io.open(k, "w", encoding="utf-8", newline="").write(s)
    nb = io.open(k, "rb").read()
    assert b"\r" not in nb
    print("%-14s md5=%s  %d B (%+d)" % (tag, hashlib.md5(nb).hexdigest().upper(), len(nb), len(nb) - len(b)))


SEG = "((qs1 - qs0) * a.k > (int64_t)4096)"

# ---- v655 / v656：segGate 阈值 ----
for tag, val in (("v655-sg8k", 8192), ("v656-sg2k", 2048)):
    dst, k, s, b = fresh(tag)
    assert s.count(SEG) == 1, tag
    s = s.replace(SEG, "((qs1 - qs0) * a.k > (int64_t)%d)" % val)
    assert s.count("const bool segGate") == 1
    save(k, s, b, tag)

# ---- v657：QM 512 -> 256 ----
dst, k, s, b = fresh("v657-qm256")
for cand in ("constexpr int64_t GRID_QMAX   = 512;", "GRID_QMAX   = 512", "QM = 512"):
    if cand in s:
        print("   QM 锚点 =", cand)
        break
else:
    raise AssertionError("QM 锚点没找到")
s = s.replace(cand, cand.replace("512", "256"), 1)
save(k, s, b, "v657-qm256")

# ---- v658：段门掩码读 uint32 -> int64（次数减半，纯删一半读）----
dst, k, s, b = fresh("v658-mk64")
OLD_MK = """                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                    PipeBarrier<PIPE_ALL>();             // V(CompareScalar) 写完掩码 → 标量读掩码字
                    const int32_t nseg = (int32_t)(al >> 5);
                    for (int32_t s = 0; s < nseg && cntq < kk; ++s) {
                        // [v648] 每 32 段 = 1 个 uint32 掩码字；该字全零 ⇒ 这 32 lane 一个命中都没有
                        if (mkw.GetValue((uint32_t)s) == 0u) { continue; }
"""
assert s.count(OLD_MK) == 1
NEW_MK = """                    // [v658 · 本发唯一变量] 段门掩码读改成 64 lane 一组：每对读次数 64 → 32。
                    //   只判「64 lane 内是否一个命中都没有」⇒ 与位序无关（全零判据），语义与 v648 逐位等价
                    //   （零组仍然 continue，非零组仍然按 32 lane 逐段发 GatherMask）。
                    //   ⚠️ `LocalTensor<int64_t>::GetValue` 在本仓**没上过真机**（v383 NOTES L947 明确写着；
                    //   `SetValue` 上过，见 v429 8/8）⇒ 本包同时是一次 API 可用性验证。
                    LocalTensor<int64_t> mkw64(TPosition::VECCALC, oMK, (uint32_t)(NB >> 6));
                    PipeBarrier<PIPE_ALL>();             // V(CompareScalar) 写完掩码 → 标量读掩码字
                    const int32_t nseg = (int32_t)(al >> 5);
                    for (int32_t s = 0; s < nseg && cntq < kk; ++s) {
                        // 每 2 个 32 lane 段 = 1 个 int64 字；零字 ⇒ 这 64 lane 一个命中都没有
                        if (mkw64.GetValue((uint32_t)(s >> 1)) == (int64_t)0) { continue; }
"""
s = s.replace(OLD_MK, NEW_MK)
assert "mkw64.GetValue" in s
save(k, s, b, "v658-mk64")
