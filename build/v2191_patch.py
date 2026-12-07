# -*- coding: utf-8 -*-
"""[v2191-us4-b12] 生成器：从 `v2136-c2-thin-unlock` 复制出本包，**只改 host 一个常数**。

为什么用脚本而不是手改：本包的全部价值就是"`op_kernel/` 三个文件与基线**逐字节相同**"，
所以复制面必须由机器保证（逐文件 md5 断言），不能靠人眼。锚点断言 `count == 1` 同理 ——
将来谁在父包那一段里插一行，本脚本立刻炸掉，而不是静默改错位置。

用法：
    python -X utf8 -B build/v2191_patch.py          # 生成 / 覆盖 ops/radius/v2191-us4-b12/
    python -X utf8 -B build/v2191_patch.py --check  # 只校验磁盘现状与生成结果一致（CI 用）
"""
import hashlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2191-us4-b12')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

# 父包 md5（2026-12-02 现场读；`radius.cpp` 与 v2136 NOTES 一致）
MD5_EXPECT = {
    'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
    'op_kernel/radius.cpp': 'f1c4236dce5f6642a1446dedff3938a3',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
}

# ---- 唯一变量的两处功能行（父包 L222 / L225），锚点必须唯一 ----
A_OLD = '        int32_t cap = wide_axis ? block_dim : 20;\n'
A_NEW = '''        // ===== [v2191 · 唯一变量] µs 四格的 `cap` 常数：20 → `US4_CAP` = 12 =====
        //   只改这一个常数（下面两处引用同一常量），**kernel 与两个头文件逐字节不动**。
        //   想换档（例如父包 L236-237 预留的 `B=15` 那一档）⇒ 只改下面这一行。
        //
        //   为什么是 12：`bstar`（v2098）随后会把 `m=75` 钉到
        //     `B = ceil(75 / ceil(75/12)) = ceil(75/7) = 11`（每核 7 条查询）
        //   ⇒ 本发实测的就是 **`nq 4→7` 换 `B 19→11`** 这一档（`m=28` 则 `B 14→10`、`nq 2→3`）。
        //   模型（`t0` 用 `t0(1)=3.547`/`t0(20)=5.090` 的两点弦 = 0.0812 µs/块；
        //   `prep` 与 `c_q` 由 T37 的 `c1 = 6.930 = t0(19) + prep + 4·c_q` 反解，`c_q = 0.2253`）：
        //     Δt = 0.0812·(11 − 19) + 0.2253·(7 − 4) = −0.650 + 0.676 = **+0.026 µs（打平）**
        //   ⇒ 本发**不指望赚钱**，它是**标定发**：判题机 `t0` 只有三个点，而 `B` 在 8/12/16 上
        //     各已有一次负读数（`v1943` B=8 c1 +4.57、`v1998` B=12 c1 +2.08、`v617` B=16 c1 +11.197 绝对值，
        //     单位 µs），但 `v1998` 的 B=12 与 kernel 批量改动（`Tb=4` + 宽魔数链）**混在一个包里**
        //     ⇒ 至今**没有**"纯 host 单变量"的 `B` 读数。本发就是那一发：
        //       Δt ∈ ±0.3 µs ⇒ `c_q ≈ 0.22` 成立，`B` 轴的账可以继续用；
        //       Δt ≥ +1.5 µs ⇒ `nq>4` 之后每查询价明显变大，`B` 轴按 v1943 的结论永久关闭。
        //   ⚠️ 0.363 µs/块只属于 [20,40] 段，**不许下推到 20 以下**（AGENTS §0.5-2）；
        //     1→20 段只有两点弦 0.0812，而上凸曲线的弦是**下界** ⇒ 真实省下的更少、`c_q` 侧更多
        //     ⇒ 模型对"降 B"整体偏乐观。`wide_axis` 为真的 ms 四格根本不进本段（`cap = block_dim`）。
        //   回滚：把 `US4_CAP` 改回 20 ⇒ 与父包**逐字节等价**的行为（本包只此一行有功能含义）。
        constexpr int32_t US4_CAP = 12;
        int32_t cap = wide_axis ? block_dim : US4_CAP;
'''
B_OLD = '            cap = (halfm < 20) ? (int32_t)halfm : 20;\n'
B_NEW = '            cap = (halfm < (int64_t)US4_CAP) ? (int32_t)halfm : US4_CAP;\n'


def md5f(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def build_host():
    p = os.path.join(SRC, 'op_host/radius.cpp')
    with io.open(p, encoding='utf-8', newline='') as f:
        src = f.read()
    assert '\r' not in src, '父包 host 里出现 CR（不是纯 LF）'
    for name, old in (('A', A_OLD), ('B', B_OLD)):
        assert src.count(old) == 1, '锚点 %s 不唯一: %d 处' % (name, src.count(old))
    out = src.replace(A_OLD, A_NEW).replace(B_OLD, B_NEW)
    # 反向断言：改完只应剩 `US4_CAP` 引用，不再有裸 `20` 当 cap
    assert 'wide_axis ? block_dim : 20' not in out
    assert 'halfm < 20' not in out
    assert out.count('constexpr int32_t US4_CAP = 12;') == 1
    assert out.count('int32_t cap = wide_axis ? block_dim : US4_CAP;') == 1
    assert out.count('cap = (halfm < (int64_t)US4_CAP) ? (int32_t)halfm : US4_CAP;') == 1
    assert out.count('US4_CAP') == 6, out.count('US4_CAP')   # 3 行功能 + 3 处注释
    # 保留 [v2121] 回滚注释（它与 bstar 一起构成父包的证据链，不许删）
    assert '[v2121] 回滚 v2115/v2119' in out
    return out


def main():
    check = '--check' in sys.argv
    for rel in FILES:
        p = os.path.join(SRC, rel)
        assert os.path.isfile(p), p
        got = md5f(p)
        assert got == MD5_EXPECT[rel], '父包 md5 变了: %s 期望 %s 实得 %s' % (rel, MD5_EXPECT[rel], got)
    host = build_host()

    if not check:
        for rel in FILES:
            d = os.path.join(DST, rel)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            if rel == 'op_host/radius.cpp':
                with io.open(d, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(host)
            else:
                shutil.copyfile(os.path.join(SRC, rel), d)   # 逐字节复制

    print('== v2191-us4-b12 交付面（4 个上传文件）==')
    tot = 0
    for rel in FILES:
        d = os.path.join(DST, rel)
        assert os.path.isfile(d), d
        raw = open(d, 'rb').read()
        crlf = raw.count(b'\r\n')
        lf = raw.count(b'\n')
        tot += len(raw)
        same = '逐字节相同' if md5f(d) == MD5_EXPECT[rel] else '**已改**'
        print('  %-32s %7d B  CRLF=%d  LF=%d  md5=%s  %s'
              % (rel, len(raw), crlf, lf, md5f(d), same))
        assert crlf == 0, rel
    print('  合计 %d B  (< 390000: %s)' % (tot, tot < 390000))
    assert tot < 390000
    if check:
        # 磁盘上的 host 必须与"现算出来的"逐字节一致
        d = os.path.join(DST, 'op_host/radius.cpp')
        cur = io.open(d, encoding='utf-8', newline='').read()
        assert cur == host, '磁盘 host 与生成结果不一致（有人手改过？）'
    print('OK%s' % ('  (--check)' if check else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
