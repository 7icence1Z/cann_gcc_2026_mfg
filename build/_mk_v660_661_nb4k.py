# -*- coding: utf-8 -*-
"""v660-nb4k-bigm / v661-nb4k-c4class：把「块宽 4096」按形状门收窄。

来源 = 今晚 v659-nb4k（NB 一律 4096）的判题机读数：
  c5 **906 → 800 µs（−11.7%）**、c4 **1301 → 1279（−1.8%）**，但 c7 +885%（UB 越界 ⇒ 退回标量链）、
  c1 +48.8%、c3 +8.7%（它们也被抬到 4096，多付了固定开销）。⇒ 方向对，门要收窄。

  v660-nb4k-bigm : 只在 `(每核查询数 × k) > 16000` 的格子用 4096（真机读数里只命中 c5 那一档）
  v661-nb4k-c4cls: `DD==2 && !fp16 && 每核 k 总量 > 4000` 用 4096（c4 那一档；c1/c2/c7 不动）

两只都只改 NB 那一条三元表达式；c6 的 `512` 分支、`GrdChunk<DD>::NB` 默认值逐字不动。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
OLD = "3C07DBB271F83C47E8C01EF950782F44"

OLD_NB = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""

SPECS = [
    ("v660-nb4k-bigm",
     """    // ===== [v660 · 本发唯一变量] 块宽 4096，只给「每核 k 总量 > 16000」的格子 =====
    //   真机来源 v659（NB 一律 4096）：c5 906→800 µs（−11.7%）、c4 −1.8%，
    //   但 c7 因 UB 越界退回标量链 +885%、c1 +48.8%、c3 +8.7% ⇒ 只留大 m 档。
    //   机制：dig-ref 的 c4/c5 账说成本是「每次 2048-lane 块访问 ≈1317 cycle」的固定价，块宽翻倍 ⇒ 次数减半。
    const int64_t perCore = (qs1 - qs0) * a.k;
    const int64_t NB  = (perCore > (int64_t)16000)
                            ? (int64_t)4096
                            : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                                   : (int64_t)GrdChunk<DD>::NB);
"""),
    ("v661-nb4k-c4cls",
     """    // ===== [v661 · 本发唯一变量] 块宽 4096，只给 c4 那一档（DD==2 ∧ fp32 ∧ 每核 k 总量 > 4000）=====
    //   与 v660 的差别只在门的形状集合：v660 打 c5（D=3/fp16 的大 m 档），本包打 c4（D=2/fp32 中 m 档）。
    //   v659 里 c4 只拿到 −1.8%，本包验证「那是被其它格的 UB 挤压/噪声掩盖，还是本来就这么小」。
    const int64_t perCore = (qs1 - qs0) * a.k;
    const int64_t NB  = ((DD == 2) && (!FP16) && (perCore > (int64_t)4000))
                            ? (int64_t)4096
                            : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                                   : (int64_t)GrdChunk<DD>::NB);
"""),
]

for name, new in SPECS:
    dst = os.path.join("ops", "radius", name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    os.remove(os.path.join(dst, "NOTES.md"))
    k = os.path.join(dst, r"op_kernel\radius.cpp")
    kb = io.open(k, "rb").read()
    assert hashlib.md5(kb).hexdigest().upper() == OLD, name
    s = io.open(k, encoding="utf-8", newline="").read()
    assert "\r" not in s
    assert s.count(OLD_NB) == 1, name
    s = s.replace(OLD_NB, new)
    assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
    io.open(k, "w", encoding="utf-8", newline="").write(s)
    nb = io.open(k, "rb").read()
    assert b"\r" not in nb
    print("%-16s md5=%s  %d B (%+d)" % (name, hashlib.md5(nb).hexdigest().upper(), len(nb), len(nb) - len(kb)))
