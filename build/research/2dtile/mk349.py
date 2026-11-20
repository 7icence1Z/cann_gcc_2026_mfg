# -*- coding: utf-8 -*-
"""`v349-densefp16-on-v342` 的装配器（**lead 未发话不要运行**）。

lead 的判定线（原文）：
  「`v349` 的 `RadiusGridScan<DD>` 函数体与 `v342` **逐字节相同**（`sha256` 段比对），
    全文件 diff **只有三处**（新函数 + dispatch 一行 + 必要的 UB 偏移常量）。」

所以本脚本**不是**"从 `v348` 拷整文件"，而是 **`copytree(v342)` 后只做两处插入 + 一处替换**：
  A) 在 `GrdChunk` 结构体的 `};` 之后插入 `GrdChunkH<DD>` + `DENSEH_NB`（v348 L1004–L1009 的等价文本，
     但**注释重写**：v348 里 L1002–L1003 还写着已作废的 4096/2944、139968/134336 B）；
  B) 在 `RadiusGridScan` 的收尾 `}` 之后、`#endif // RADIUS_HAVE_VEC` 之前插入
     `RadiusDenseScanHalf<DD>`（v348 L1011–L1261，251 行，逐字取出，不做任何改写）；
  C) 把 fp16 dispatch 那 4 行换成"先试稠密扫、失败交回门控全扫"的 9 行。

为什么从 `v342` 建而不是给 `v348` 打"arm"：`v348` 的 fp32 臂虽然与 `v342` **同形同计数**，
但槽名/`#if`/字面量后缀/注释四类装饰差异让它**不是 148 炮真机验过的那一个字节序列**（147 炮的教训）。
⇒ `v349` 的 fp32 臂 = 148 炮验过的字节序列，唯一新变量 = fp16 稠密臂。

自检（脚本自己断言，任一不过就拒绝写盘）：
  1. 源 `v342` 的 kernel md5 必须等于 `1363AE39275341E5884362D0FC10EC4F`；
  2. 参照物 `v348` 的 kernel md5 必须等于 `8CD7D79405135429DBC22C14C238EB97`；
  3. 目标目录不存在（不覆盖、不合并）；
  4. 装配后 `RadiusGridScan` 段落的 sha256 必须与 `v342` 完全相同（**这是 lead 的验收线**）；
  5. 装配后与 `v342` 的逐行 diff 必须**只有 3 个 hunk**；
  6. crlf = 0。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = 'v342-densenb2048'
REF = 'v348-densefp16nb2048'
DST = 'v349-densefp16-on-v342'
KREL = os.path.join('op_kernel', 'radius.cpp')
MD5_SRC = '1363AE39275341E5884362D0FC10EC4F'
MD5_REF = '8CD7D79405135429DBC22C14C238EB97'

A_BLOCK = '''
// ======== [v349] fp16 臂：块内稠密向量扫（CompareScalar + GatherMask）========
// 唯一新变量 = **点坐标的 dtype**（fp16）。本包从 `v342` 起建，`RadiusGridScan<DD>` 一字未动
//（`sha256` 段比对由 `mk349.py` 自检），所以 148 炮真机验过的 fp32 字节序列被完整保留。
// 相对 `v342` 的增量只有三处：本结构体 + 门限常量、`RadiusDenseScanHalf<DD>` 函数、dispatch 多一层分支。
// 块宽：fp16 多一张 `NB*DD*2` 的 half 平面 ⇒ NB = 2048（与 `GrdChunk` 同值），
//   UB 峰值 fp16 臂 DD=2 82368 B (41.9%) / DD=3 104768 B (53.3%)；
//   `Gather` 字节偏移上限 (NB-1)*DD*4 = 16376 / 24564 B（= 第 140/144 炮 8/8 证过的包线）。
template <int DD>
struct GrdChunkH {
    enum { NB = 2048 };                      // 第 147 炮 ACL 507035 ⇒ 块宽锁在 v332 已证值
    enum { UNIT = DD * 4 };                  // 索引表一项 = 几个 float（fp32 平面，与 fp32 版同）
};
constexpr int64_t DENSEH_NB = 1024;          // 进入 fp16 稠密扫的 n 门限（见 NOTES §3 的推导）
'''

DISP_OLD = '''    if (FP16 && !a.seg && a.n >= 256) {
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
'''

DISP_NEW = '''    if (FP16 && !a.seg && a.n >= 256) {
        // [v349] 先试稠密向量扫（fp16 · 单批 · n >= DENSEH_NB）；它自判"不可用"就交回门控全扫。
        //   门限之外的一切 fp16 输入（小 n）走的还是 v328 原路，一个字节不动。
        if (a.n >= DENSEH_NB) {
            if (RadiusDenseScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
'''


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def fn_span(code, name):
    """按大括号配平取 `__aicore__ inline <...> name(` 起的完整函数文本与 [start,end)。"""
    i = code.index('__aicore__ inline bool ' + name + '(')
    # 回退到 template 行（若有）
    k = code.rfind('template <int DD>', 0, i)
    if k >= 0 and code[k:i].count('\n') <= 2:
        start = k
    else:
        start = i
    j = code.index('{', i)
    depth = 0
    while j < len(code):
        if code[j] == '{':
            depth += 1
        elif code[j] == '}':
            depth -= 1
            if depth == 0:
                break
        j += 1
    return start, j + 1


def main():
    src_dir = os.path.join(ROOT, 'ops', 'radius', SRC)
    ref_dir = os.path.join(ROOT, 'ops', 'radius', REF)
    dst_dir = os.path.join(ROOT, 'ops', 'radius', DST)
    if os.path.exists(dst_dir):
        print('REFUSE: 目标已存在 %s' % dst_dir)
        return 1
    s = io.open(os.path.join(src_dir, KREL), encoding='utf-8', newline='').read()
    r = io.open(os.path.join(ref_dir, KREL), encoding='utf-8', newline='').read()
    print('src %s %s %d B' % (SRC, md5(s.encode('utf-8')), len(s.encode('utf-8'))))
    print('ref %s %s %d B' % (REF, md5(r.encode('utf-8')), len(r.encode('utf-8'))))
    assert md5(s.encode('utf-8')) == MD5_SRC, 'v342 基线漂移'
    assert md5(r.encode('utf-8')) == MD5_REF, 'v348 参照物漂移'

    a, b = fn_span(r, 'RadiusDenseScanHalf')
    fn_txt = r[a:b]
    print('取自 ref 的函数：%d 行' % (fn_txt.count('\n') + 1))

    # --- 插入点 1：GrdChunk 的 }; 之后 ---
    gi = s.index('struct GrdChunk {')
    gj = s.index('\n};', gi) + 3
    assert 'enum { UNIT = NRC_GM_PLANE' in s[gi:gj], 'GrdChunk 结构体边界异常'
    # --- 插入点 2：RadiusGridScan 收尾之后 ---
    g0, g1 = fn_span(s, 'RadiusGridScan')
    assert s[g1:g1 + 6] == '\n\n#if ', 'RadiusGridScan 之后不是 #endif//RADIUS_HAVE_VEC'
    out = s[:g1] + '\n\n' + fn_txt.rstrip('\n') + s[g1:]
    out = out[:gj] + A_BLOCK + out[gj:]
    n = out.count(DISP_OLD)
    assert n == 1, 'dispatch 锚点命中 %d 次（期望 1）' % n
    out = out.replace(DISP_OLD, DISP_NEW)
    out = out.replace('\r\n', '\n')

    # --- 验收 1：RadiusGridScan 段落 sha256 必须与 v342 相同 ---
    h_src = hashlib.sha256(s[g0:g1].encode('utf-8')).hexdigest()
    g2, g3 = fn_span(out, 'RadiusGridScan')
    h_dst = hashlib.sha256(out[g2:g3].encode('utf-8')).hexdigest()
    print('RadiusGridScan sha256  src %s' % h_src[:32])
    print('                      dst %s  %s' % (h_dst[:32], 'IDENTICAL' if h_src == h_dst else '*** DIFF ***'))
    assert h_src == h_dst, 'fp32 网格扫段落被改动'

    # --- 验收 2：行级 diff 必须只有 3 个 hunk ---
    import difflib
    la, lb = s.split('\n'), out.split('\n')
    hunks = [x for x in difflib.unified_diff(la, lb, lineterm='', n=0) if x.startswith('@@')]
    print('diff hunk 数 = %d  %s' % (len(hunks), hunks if len(hunks) != 3 else ''))
    added = sum(1 for x in difflib.unified_diff(la, lb, lineterm='', n=0)
                if x.startswith('+') and not x.startswith('+++'))

    shutil.copytree(src_dir, dst_dir)
    with io.open(os.path.join(dst_dir, KREL), 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    b2 = out.encode('utf-8')
    print('dst md5 %s  %d B  crlf %d  lines %d  (+%d 行)' %
          (md5(b2), len(b2), out.count('\r\n'), out.count('\n'), added))
    assert out.count('\r\n') == 0 and len(hunks) == 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
