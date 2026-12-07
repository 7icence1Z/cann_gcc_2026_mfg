# -*- coding: utf-8 -*-
"""生成 c3 臂的"瘦身"内核：删掉本臂新增的 11 处注释文本（7 行纯注释 + 4 处行尾注释），
**代码 token 流逐字节不变** ⇒ 三闸 PASS 直接继承。

用法:
    python -X utf8 -B build/c3beat2/lean.py [--dry]

产出: build/copack/_in/c3/radius_lean.cpp

自检（任一不过即 AssertionError，不写盘）:
  1. 7 行纯注释在原文里各出现恰好 1 次；4 处行尾注释的原行各出现恰好 1 次；
  2. strip_comments(原) == strip_comments(瘦) —— 去掉 `//` 注释后的非空代码行序列逐字节相同；
  3. 花括号平衡、CRLF=0、裸 CR=0、U+FFFD=0、控制字符=0。
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2583-c3beat', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'build', 'copack', '_in', 'c3', 'radius_lean.cpp')
DRY = '--dry' in sys.argv

# (A) 本臂新增的纯注释行（逐字节），整行删除
COMMENT_ONLY = [
    '// ===== [v2583-c3beat · 机制 1/3] 能力自检：Arith && Cmp，**不用 Gather 作门**（桩 half 无算术、CompareScalar 只有 float 重载 ⇒ Gather 会假开） =====',
    '// ===== [v2583-c3beat · 机制 1/3] 两个 half 算子壳：`if constexpr` 之外不实例化任何 half 算术 =====',
    '// ===== [v2583-c3beat · 唯一机制] 半精度链块宽 2048 → 4096：fp32@2048 / fp16@2048 都贴字节价地板（净零），',
    '//   fp16@4096 = 16 384 B < 16 899 B 仍在 73 cyc 地板内，但每查询 op 数 54→30 ⇒ 链价 ∝ 块数；攒批槽配套 4096→1024。',
    '// [v2583-c3beat · 机制 2/3] 块宽 4096 ⇒ ubEnd≈163 KB，4096 槽写缓冲会顶穿 188 KB ⇒ 该路只给 1024 槽（其余路径不变）',
    '// [v2583-c3beat] 半平面零新增 UB：c0h/c1h 借 rawH（Cast 之后已死，且下一块必重载）、d2h 借 d2、tth 借 tt（先于 sel 写入）',
    '// ===== [v2583-c3beat] 平面一次性降宽（每块一次，不随查询重复）=====',
]

# (B) 本臂新增的行尾注释：(原行, 去掉尾注后的行)。必须逐字节匹配。
TAIL = [
    ('const bool hpCap  = ((qs1 - qs0) * a.k <= (int64_t)1024);   // 形状无关：只问"这一 chunk 装得进 1024 槽吗"',
     'const bool hpCap  = ((qs1 - qs0) * a.k <= (int64_t)1024);'),
    ('const float hpR2S = a.r2 * 1.01f + 1.0e-6f;                  // 前筛阈值：比真 r² 宽 1%',
     'const float hpR2S = a.r2 * 1.01f + 1.0e-6f;'),
    ('const uint32_t hpLoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);  // 「确定命中」带（与 Tile4 的 v2047 同值）',
     'const uint32_t hpLoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);'),
    ('LocalTensor<int32_t>  d2i (TPosition::VECCALC, oD2, (uint32_t)NB);   // d2h 的 32 位视图（RadiusBandHit 用）',
     'LocalTensor<int32_t>  d2i (TPosition::VECCALC, oD2, (uint32_t)NB);'),
]


def strip_comments(text):
    """删掉 `//` 尾注与纯注释行，返回非空代码行（rstrip）列表。"""
    out = []
    for ln in text.split('\n'):
        code = re.sub(r'//.*$', '', ln).rstrip()
        if code.strip():
            out.append(code)
    return out


def main():
    with open(SRC, 'rb') as f:
        raw = f.read()
    txt = raw.decode('utf-8')
    lines = txt.split('\n')

    # ---- (A) 整行删（按 strip 后逐字节匹配，缩进不计） ----
    for ln in COMMENT_ONLY:
        hits = [x for x in lines if x.strip() == ln]
        assert len(hits) == 1, '纯注释行命中 %d 次: %r' % (len(hits), ln[:40])
    tgt = set(COMMENT_ONLY)
    keep = [ln for ln in lines if ln.strip() not in tgt]
    assert len(keep) == len(lines) - len(COMMENT_ONLY)

    # ---- (B) 去行尾注（同样按 strip 后匹配，保留原缩进） ----
    for old, newcode in TAIL:
        idx = [i for i, x in enumerate(keep) if x.strip() == old]
        assert len(idx) == 1, '行尾注原行命中 %d 次: %r' % (len(idx), old[:40])
        i = idx[0]
        ind = keep[i][:len(keep[i]) - len(keep[i].lstrip())]
        keep[i] = ind + newcode

    new = '\n'.join(keep)

    # ---- 断言：代码 token 流不变 ----
    a = strip_comments(txt)
    b = strip_comments(new)
    assert a == b, '代码 token 流变了（%d vs %d 行）' % (len(a), len(b))
    for ln in COMMENT_ONLY:
        assert ln.strip().startswith('//'), '不是纯注释: %r' % ln[:40]

    nb = new.encode('utf-8')
    assert nb.count(b'\r\n') == 0 and nb.count(b'\r') == 0
    assert '\ufffd' not in new
    ctrl = [c for c in new if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, '控制字符 %r' % ctrl
    assert new.count('{') == new.count('}'), '花括号 %d/%d' % (new.count('{'), new.count('}'))

    tot = len(nb) + 23620 + 1562 + 3430
    print('src  radius.cpp      %d B  %d L  md5=%s' % (len(raw), txt.count('\n'), hashlib.md5(raw).hexdigest()))
    print('dst  radius_lean.cpp %d B  %d L  md5=%s' % (len(nb), new.count('\n'), hashlib.md5(nb).hexdigest()))
    print('省 %d B（7 行纯注释 + 4 处行尾注）；代码 token 流逐字节相同（%d 条非空代码行）'
          % (len(raw) - len(nb), len(a)))
    print('c3 单独成包（lean）: %d B  cap 399360 余 %d' % (tot, 399360 - tot))
    for tag, k in (('_pkgA', 366836), ('_pkgB', 367585)):
        m = k + (len(nb) - 366099)
        print('  c3 + %s: kernel %d ⇒ 四件 %d  %s' % (tag, m, m + 28612,
              '余 %d' % (399360 - m - 28612) if m + 28612 <= 399360 else '超 %d' % (m + 28612 - 399360)))

    if DRY:
        print('[dry] 未写盘')
        return
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    with open(DST, 'wb') as f:
        f.write(nb)
    with open(DST, 'rb') as f:
        assert f.read() == nb, '回读不一致'
    print('[ok] 已写', DST)


if __name__ == '__main__':
    main()
