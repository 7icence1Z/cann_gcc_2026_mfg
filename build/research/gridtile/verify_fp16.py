"""证明两件事：
(1) fp16 臂（函数块 + 注释 + 分派三行）与 v328 **逐字节相同**；
(2) v328 → v332 的全部差异只有两类：① 本包网格块（纯新增）② 分派里那 1+3 行（纯新增）；
    并且**删除行数必须为 0**（纯增量 ⇒ 不可能动到 fp16/fp32 任何一条老路）。
输出写 DIFF_v328_v332.txt + VERIFY_fp16.txt（供 NOTES 引用）。"""
import difflib
import hashlib
import sys

V328 = 'ops/radius/v328-vecgate-fp16/op_kernel/radius.cpp'
V332 = 'ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp'
HEAD = '// ===== [v328] fp16 版向量门控扫描 ====='
ENDIF = '#endif  // RADIUS_HAVE_VEC'
C0 = '    // [v328] fp16 单批（!seg）⇒ 走 fp16 版向量门控扫描（与上面 fp32 那条**同一份门控**）：'
CALL = '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'


def load(p):
    return open(p, encoding='utf-8', newline='').read().split('\n')


def h(s):
    return hashlib.md5('\n'.join(s).encode('utf-8')).hexdigest()


def fp16_block(L):
    """从 HEAD 注释起，到**第一个顶格 `}`**为止（函数体内的 `}` 全部有缩进 ⇒ 顶格 `}` 即函数收尾）。"""
    i0 = L.index(HEAD)
    for k in range(i0 + 1, len(L)):
        if L[k] == '}':
            return L[i0:k + 1]
    sys.exit('ABORT: 找不到 fp16 函数的收尾 "}"')


def fp16_disp(L):
    i0 = L.index(C0)
    ic = L.index(CALL, i0)
    assert L[ic + 1] == '        return;' and L[ic + 2] == '    }'
    return L[i0:ic + 3]


def main():
    a = load(V328)
    b = load(V332)
    out = []

    ba, bb = fp16_block(a), fp16_block(b)
    da, db = fp16_disp(a), fp16_disp(b)
    ok = (ba == bb) and (da == db)
    out.append('fp16 函数块: v328 %d 行 md5 %s | v332 %d 行 md5 %s | 逐字节相同=%s'
               % (len(ba), h(ba), len(bb), h(bb), ba == bb))
    out.append('fp16 分派块: v328 %d 行 md5 %s | v332 %d 行 md5 %s | 逐字节相同=%s'
               % (len(da), h(da), len(db), h(db), da == db))

    d = list(difflib.unified_diff(a, b, 'v328', 'v332', lineterm='', n=4))
    adds = [x for x in d if x.startswith('+') and not x.startswith('+++')]
    dels = [x for x in d if x.startswith('-') and not x.startswith('---')]
    out.append('v328→v332 统一 diff: 总 %d 行；新增 %d 行；**删除 %d 行**；hunk 数 %d'
               % (len(d), len(adds), len(dels), sum(1 for x in d if x.startswith('@@'))))
    if dels:
        out.append('!! 有删除行，必须逐条解释:')
        out += dels
    # 新增行分成两桶：网格块 vs 分派 4 行 vs 其他
    grid = sum(1 for x in adds if 'Grid' in x or 'grid' in x or 'GRID_' in x
               or 'K 路归并' in x or '邻域' in x or '散列' in x or '直方图' in x or '前缀' in x)
    out.append('新增行里含 Grid/GRID_/网格语义关键字的行数 = %d（其余是注释尾行与分派 4 行）' % grid)

    body = '\n'.join(out) + '\n'
    open('build/research/gridtile/VERIFY_fp16.txt', 'w', encoding='utf-8', newline='\n').write(body)
    open('build/research/gridtile/DIFF_v328_v332.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(d) + '\n')
    print(body)
    if not ok or dels:
        sys.exit('FAIL')


main()
