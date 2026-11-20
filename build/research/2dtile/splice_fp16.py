# -*- coding: utf-8 -*-
"""把 v328 的 fp16 向量臂（`RadiusVecGateScanHalf` + 分派）原样补回 v331。

纪律：
  - 只做**插入**，fp32 函数体与其余字节不动（末尾三重自证）；
  - fp16 臂的批宽用 `VEC_QBH = 16`（= v328 的 `VEC_QB`），**不用** v331 的 `VEC_QB = 32`
    —— 改批宽是第二个未测变量，本发不做；
  - 插入块与 v328 的 L691–872 / L887–895 **逐字节相同**（含函数前那个空行）；
  - 自证 ①：用同样的两段插回 v327 == v328（证明抽取完整、v328 的 delta 只有这两段）；
  - 自证 ②：从新文件删掉两段插入 == 原文（证明没动别的行）。
用法：python -B build/research/2dtile/splice_fp16.py [--check]
"""
import hashlib
import io
import sys

SRC = 'ops/radius/v328-vecgate-fp16/op_kernel/radius.cpp'
V327 = 'ops/radius/v327-vecgate3/op_kernel/radius.cpp'
DST = 'ops/radius/v331-2dtile-fp32/op_kernel/radius.cpp'
ENDIF = '#endif  // RADIUS_HAVE_VEC'

HDR = [
    '// [v331] 本函数沿用 v328 的 **16 条/批**（新常量 `VEC_QBH`），刻意**不用** v331 的 `VEC_QB = 32`：',
    '//   本发只做"把第 140 炮的 fp16 臂补回来"这一件事，顺手改批宽 = 引入第二个未测变量',
    '//   ⇒ 用 `VEC_QBH = 16` 与原 16 条/批的行为**逐字节一致**（函数体其余一字未改）。',
    'constexpr int64_t VEC_QBH = 16;              // fp16 臂的批宽（= v328 的 VEC_QB，别和 VEC_QB 混）',
]


def blocks(src):
    """取 v328 的两段原文（0-based 切片）。"""
    fn = src[690:872]      # L691..L872：空行 + 头注释 + fp16 函数
    dp = src[886:895]      # L887..L895：分派注释 + if + call + return + }
    assert fn[0] == '', repr(fn[0])
    assert fn[1].startswith('// ===== [v328] fp16'), fn[1]
    assert any('RadiusVecGateScanHalf(const RadiusCoreArgs' in l for l in fn), 'fn head'
    assert fn[-1] == '}', repr(fn[-1])
    assert dp[0].strip().startswith('// [v328] fp16'), dp[0]
    assert any('if (FP16 && !a.seg && a.n >= 256) {' in l for l in dp), 'disp cond'
    assert any('RadiusVecGateScanHalf<DD>(' in l for l in dp), 'disp call'
    assert dp[-1] == '    }', repr(dp[-1])
    return fn, dp


def main():
    check = '--check' in sys.argv
    src = io.open(SRC, encoding='utf-8').read().split('\n')
    v327 = io.open(V327, encoding='utf-8').read()
    fn, dp = blocks(src)

    # ---- 自证 ①：同样的两段插回 v327 必须逐字节等于 v328
    rec, seen = [], 0
    for l in v327.split('\n'):
        if l == ENDIF:
            rec += (fn if seen == 0 else dp)
            seen += 1
        rec.append(l)
    assert seen == 2, seen
    assert '\n'.join(rec) == io.open(SRC, encoding='utf-8').read(), 'v328 的 delta 不止这两段'

    # ---- 带 VEC_QBH 的插入块（文本与 v328 只差 11 处标识符 + 4 行头）
    body = [l.replace('VEC_QB', 'VEC_QBH') for l in fn]
    nsub = sum(l.count('VEC_QB') for l in fn)
    fn2 = body[:2] + HDR + body[2:]

    # ---- 0. 剥掉上一轮（无空行版）插入，回到干净的 v331
    dst = io.open(DST, encoding='utf-8').read()
    old_fn = [fn[1]] + HDR + [l.replace('VEC_QB', 'VEC_QBH') for l in fn[2:]]
    for blk in ('\n'.join(old_fn) + '\n', '\n'.join(dp) + '\n'):
        if blk in dst:
            dst = dst.replace(blk, '', 1)
            print('undo: 已剥掉上一轮插入块（%d 行）' % blk.count('\n'))

    # ---- 1. 插进 v331：两处 `#endif // RADIUS_HAVE_VEC` 之前
    d = dst.split('\n')
    idx = [i for i, l in enumerate(d) if l == ENDIF]
    assert len(idx) == 2, idx
    i0, i1 = idx
    assert d[i0 - 1] == '}', repr(d[i0 - 1])
    assert d[i1 - 1] == '    }' and d[i1 - 2] == '        return;', (d[i1 - 2], d[i1 - 1])

    out = []
    for i, l in enumerate(d):
        if i == i0:
            out += fn2
        if i == i1:
            out += dp
        out.append(l)
    new = '\n'.join(out)

    # ---- 自证 ②：删掉两段插入 == 原文
    nn = new.split('\n')
    p1 = i1 + len(fn2)
    restored = nn[:i0] + nn[i0 + len(fn2):p1] + nn[p1 + len(dp):]
    assert restored == d, '插入不可逆 ⇒ 说明动到了别的行'

    if not check:
        assert '\r\n' not in new
        io.open(DST, 'w', encoding='utf-8', newline='\n').write(new)
    b = new.encode('utf-8')
    print('fn block   : %d 行（含空行与头注释；%d 处 VEC_QB -> VEC_QBH + 4 行 [v331] 说明）' % (len(fn2), nsub))
    print('disp block : %d 行' % len(dp))
    print('dst        : %d -> %d 行, %d B, crlf=%d, md5=%s'
          % (len(d), len(nn), len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
    print('自证①: 两段插回 v327 == v328  (OK)')
    print('自证②: 删掉两段插入 == 原文   (OK)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
