# -*- coding: utf-8 -*-
"""撤销 [v2272] 直方图回写 2D 合并：34 用例里 11 个 b40/csr=40 用例 FAIL ⇒
本地 stub 与真机语义都无法在线核对（FACTS §63.32 明确这一族是雷区，§63.32.4 又规定
blockLen<32∧blockCount>1 一律语义错）⇒ 按纪律回退，不动这条 DMA 形态。
回退后 v2272 与 v2270 的差别只剩「② 已删」。
"""
import io

P = r'ops\radius\v2272-csr-prefix-c6\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in s

def restore(gm):
    new = (
        '            // [v2272] 40 次「每行 1 发」（每次 sLen*4 B）⇒ 1 发 2D 跨步 DMA：\n'
        '            //   与上面读 `g*H[c0]` 那一发 `{40u, sB, gapB, 0u, 0u}` 严格镜像（src 行连续 ⇒ srcStride=0，\n'
        '            //   目标行跨步 = gapB）。c0 / sLen 都是 8 的倍数 ⇒ 基址与行长 32 B 对齐，零前提。\n'
        '            DataCopyPad(%s[(uint32_t)c0], u.hblk[(uint32_t)(40 * sLen)],\n'
        '                        {40u, sB, 0u, gapB, 0u});\n' % gm)
    old = (
        '            for (int32_t r = 0; r < 40; ++r) {\n'
        '                DataCopyPad(%s[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],\n'
        '                            {1u, sB, 0u, 0u, 0u});\n'
        '            }\n' % gm)
    assert s.count(new) == 1, gm
    return s.replace(new, old)

s = restore('gPH')
s = restore('gQH')
assert 'v2272' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('REVERT OK bytes=%d lines=%d' % (len(s.encode('utf-8')), s.count('\n')))
