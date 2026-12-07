# -*- coding: utf-8 -*-
"""v2376-c3opx7 打补丁：唯一变量 = 在 c3 查询路径上插 7 条 `Adds(d2, d2, 0.0f, al)`。

纪律：
  * 二进制读写（显式 LF），写完体检 \r\n==0 / BOM / U+FFFD / 控制字符；
  * 两个锚点都必须**恰好命中 1 次**，否则中止（防止改错位置）；
  * 血统 md5 必须等于 `6C4387B2B496C7750AF718932CE9B9D9`。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2376-c3opx7', 'op_kernel', 'radius.cpp')
BASE_MD5 = '6C4387B2B496C7750AF718932CE9B9D9'
BASE_SZ = 340492

# ---------------------------------------------------------------- 锚点 ①
A1 = ('        for (int64_t rot = 0; rot < 2 && remain > 0; ++rot) {')

N1 = '''        // ===== [v2376 · 本包唯一变量] 探针的运行门：只给 c3 那形（DD==2 ∧ FP16 ∧ k>=64）=====
        //   故意**不含** `!segGate`：`segGate = (qs1-qs0)*a.k > 4096` 依赖「每核分到多少查询」，
        //   而 m(c3) 至今未测（AGENTS §0.3 只钉死了 c4/c5/c6 的 n，m 与 k 未测）⇒ 若判题 c3 的 m 大到
        //   把 segGate 打开，含 `!segGate` 的门会让探针**一次都不执行**、c3 读出 ±0 —— 那会把
        //   「算术免费」这个错误结论当成读数，进而错误封杀整族。算术链（Adds/Mul/Add + CompareScalar）
        //   位于 `!segGate` / `segGate` 两支**之前**、两支共享，所以去掉 `!segGate` 不改变"给谁定价"，
        //   只去掉"假零"风险。
        const bool opx7 = ((DD == 2) && FP16 && (a.k >= (int64_t)64));

'''

# ---------------------------------------------------------------- 锚点 ②
A2 = '''                Add(d2, d2, tt, al);
                }
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);'''

N2 = '''                Add(d2, d2, tt, al);
                }
                // ===== [v2376 · 本包唯一变量] 7 条**逐位恒等**的 `Adds(d2, d2, 0.0f)`：给 c3 的算术定真价 =====
                //   等价性：d2 = (x-qx)^2 + (y-qy)^2 恒 >= 0（有限 / +inf / NaN 三类输入）；IEEE 下 x+(+0)
                //   逐位回 x；第 7 条的输出立刻被紧跟着的 `CompareScalar` 读 ⇒ 掩码逐位不变 ⇒ 输出逐字节相同。
                //   串行依赖链是**故意**的：测的是单 op 价的保守上界（见 NOTES §5 / §8）。
                if (opx7) {
                    Adds(d2, d2, 0.0f, al);
                    Adds(d2, d2, 0.0f, al);
                    Adds(d2, d2, 0.0f, al);
                    Adds(d2, d2, 0.0f, al);
                    Adds(d2, d2, 0.0f, al);
                    Adds(d2, d2, 0.0f, al);
                    Adds(d2, d2, 0.0f, al);
                }
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);'''


def main():
    raw = open(PKG, 'rb').read()
    md5 = hashlib.md5(raw).hexdigest().upper()
    print('[patch] 现状 %d B  md5=%s' % (len(raw), md5))
    if md5 != BASE_MD5 or len(raw) != BASE_SZ:
        raise SystemExit('血统 md5/字节数不符，中止（%s / %d）' % (md5, len(raw)))

    if b'\r\n' in raw:
        raise SystemExit('血统文件本身含 CRLF，中止')
    txt = raw.decode('utf-8')

    for tag, anchor in (('A1', A1), ('A2', A2)):
        c = txt.count(anchor)
        print('[patch] 锚点 %s 命中 %d 次' % (tag, c))
        if c != 1:
            raise SystemExit('锚点 %s 命中 %d 次（必须 1）—— 中止' % (tag, c))

    txt = txt.replace(A1, N1 + A1)
    txt = txt.replace(A2, N2)

    # 体检（写盘前）
    bad = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    if bad:
        raise SystemExit('控制字符 %r' % bad[:8])
    for ch in ('\ufeff', '\ufffd'):
        if ch in txt:
            raise SystemExit('出现脏字符 %r' % ch)

    out = txt.encode('utf-8')
    with open(PKG, 'wb') as f:
        f.write(out)

    # 体检（写盘后，从盘上再读一遍）
    again = open(PKG, 'rb').read()
    assert again == out, '写盘回读不一致'
    assert b'\r\n' not in again, 'CRLF 出现'
    assert not again.startswith(b'\xef\xbb\xbf'), 'BOM 出现'
    t2 = again.decode('utf-8')
    assert '\ufffd' not in t2
    ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, '控制字符'
    nlines = io.open(PKG, encoding='utf-8', newline='').read().count('\n') + 1
    print('[patch] 完成 %d B (Δ%+d) md5=%s lines=%d crlf=0 ctrl=0'
          % (len(again), len(again) - len(raw), hashlib.md5(again).hexdigest().upper(), nlines))
    print('[patch] 新增 Adds 条数 = %d' % t2.count('Adds(d2, d2, 0.0f, al);'))


if __name__ == '__main__':
    main()
