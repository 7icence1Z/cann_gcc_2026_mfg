# -*- coding: utf-8 -*-
"""v222-wrapdistidx 建包脚本（从 v218-wrapscan 整包复制，只给 op_kernel/radius.cpp 打补丁）。

只做三件事（全部是文本替换，替换前断言锚点唯一）：
  1) 顶部契约注释 C5 改写（唯一一处注释改动，见 NOTES §1.7「口径偏差」）；
  2) 在 RadiusScanQuery 之前插入 RadiusScanQueryDist（新选择器）+ 上限常数；
  3) 在 RadiusScanQuery 顶部插入分派：0 < k <= 128 走新选择器，否则退化为底座环绕扫描。

纪律：
  * 只写 ops/radius/v222-wrapdistidx/ 与 build/_v222_*；
  * tools/radius_ref.py 只读（md5 断言）；
  * 一律 io.open(..., newline='\\n') ⇒ LF-only，写完断言没有 CR。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v222-wrapdistidx')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
REF_MD5 = 'f40900b3a38e03b04044d501f69e9ca9'
KREL = 'op_kernel/radius.cpp'

C5_OLD = "//   C5 收满 K 个就停：first-K 按**扫描序**截断，不是按距离取最近 K\n"
C5_NEW = ("//   C5 [v222] 0 < K <= 128 时**保留 d2 最小的 K 个**、按 j 升序写槽（distidx）；\n"
          "//      K > 128 退化为\"按扫描序取前 K\"（= v218 底座语义，分派见 RadiusScanQuery 顶部）\n")

ANCHOR_FN = ("// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，")

HELPER = r'''
// [v222] distidx 选择器：在**同一个环绕池**里只换"取哪 K 个"。
//   底座（v218）= 按扫描序取前 K、收满即停；本函数 = 扫**全部**命中，用定长栈数组
//   留下 d2 最小的 K 个（d2 相等时保留**扫描序在前**的那一个，与参照格
//   `np.argsort(d2, kind='stable')` 的 tie-break 一致），再按 **j 升序**写槽位（不是距离序）。
//   池、门控 `d2 <= r*r`、自剔除式 `(j - xb) == (i - yb)`、row0 = i、row1 = 全局 j、
//   未命中槽 (-1,-1)、槽布局 `[i*k, (i+1)*k)` 与底座逐字相同 ⇒ 单变量。
//   只有 `0 < k <= kRadiusDistCap` 会进来（定长缓冲，不动态分配、不新头文件）。
const int64_t kRadiusDistCap = 128;   // [v222] 选择缓冲上限；v195 已实测这颗芯片 1.5 KB 标量栈可用

template <int DD, bool FP16>
__aicore__ inline void RadiusScanQueryDist(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                           __gm__ uint8_t *xbase,
                                           float y0, float y1, float y2,
                                           float r2, int64_t k, bool ignSame,
                                           __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    float bd[kRadiusDistCap];
    int64_t bj[kRadiusDistCap];
    int64_t got = 0;     // 已保留的候选数（最终 = min(命中数, k)）
    // 池与扫描序完全照抄底座的环绕两段：pass 0 = [xb, xe)（seg 开时 xe == n），pass 1 = [0, xb)
    for (int64_t pass = 0; pass < 2; ++pass) {
        const int64_t jbeg = (pass == 0) ? xb : 0;
        const int64_t jend = (pass == 0) ? xe : xb;
        for (int64_t j = jbeg; j < jend; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (!(d2 <= r2)) { continue; }
            if (ignSame && (j - xb) == (i - yb)) { continue; }
            // bd[] 恒为 **d2 升序**（等距者按扫描序先后排列），满 k 个后只收"严格更近"的：
            //   `d2 == bd[k-1]` 的后来者一律丢掉 ⇒ 等距时保留"扫描序在前"的那个
            //   （= 参照格 `argsort(d2, kind='stable')` 的 tie-break）。
            if (got == k && !(d2 < bd[k - 1])) { continue; }
            int64_t pos = 0;
            while (pos < got && bd[pos] <= d2) { ++pos; }   // 等距 ⇒ 排在已有的相等元素之后
            if (got < k) { ++got; }
            for (int64_t t = got - 1; t > pos; --t) {       // 右移一格；满了就挤掉原来的第 k 小
                bd[t] = bd[t - 1];
                bj[t] = bj[t - 1];
            }
            bd[pos] = d2;
            bj[pos] = j;
        }
    }
    // 写槽位：按 **j 升序**（不是距离序）。j 在一条查询内互不相同 ⇒ 插入排序即可。
    for (int64_t a = 1; a < got; ++a) {
        const int64_t key = bj[a];
        int64_t b = a - 1;
        while (b >= 0 && bj[b] > key) {
            bj[b + 1] = bj[b];
            --b;
        }
        bj[b + 1] = key;
    }
    for (int64_t c = 0; c < got; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = bj[c];
    }
    // C6: 未命中槽位必须是 (-1, -1)（cnt = min(命中数, k) 的尾部）
    for (int64_t c = got; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

'''

DISPATCH_OLD = ("    const int64_t slot = i * k;\n"
                "    int64_t cnt = 0;\n")
DISPATCH_NEW = ("    const int64_t slot = i * k;\n"
                "    int64_t cnt = 0;\n"
                "    // [v222] 选择规则分派：定长缓冲放得下（0 < k <= kRadiusDistCap）就走\"保留 d2 最小的 K 个\"；\n"
                "    //   否则（k > kRadiusDistCap）退化为下面的 v218 环绕扫描\"按扫描序取前 K\"。\n"
                "    //   退化策略与\"为什么不会在 k <= 128 时触发\"见 NOTES.md §1.7。\n"
                "    if (r2 > 0.0f && k > 0 && k <= kRadiusDistCap) {\n"
                "        RadiusScanQueryDist<DD, FP16>(i, xb, xe, yb, xbase, y0, y1, y2, r2, k, ignSame, o0, o1);\n"
                "        return;\n"
                "    }\n")


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    cur = md5(REF)
    if cur.lower() != REF_MD5:
        print('FATAL: tools/radius_ref.py md5 = %s != 期望 %s（只读仪器被改过？）'
              % (cur, REF_MD5))
        return 2
    print('[1] tools/radius_ref.py md5 = %s（与期望一致，只读）' % cur.upper())

    if os.path.isdir(DST):
        print('FATAL: %s 已存在 —— 本脚本只建新包，不覆盖' % DST)
        return 2
    shutil.copytree(SRC, DST)
    print('[2] 已整包复制 v218-wrapscan -> v222-wrapdistidx')

    kpath = os.path.join(DST, KREL)
    with io.open(kpath, 'r', encoding='utf-8', newline='') as f:
        txt = f.read()
    if '\r' in txt:
        print('FATAL: 源 kernel 含 CR')
        return 2

    # --- 补丁 1：C5 注释
    if txt.count(C5_OLD) != 1:
        print('FATAL: C5 注释锚点命中 %d 次（应为 1）' % txt.count(C5_OLD))
        return 2
    txt = txt.replace(C5_OLD, C5_NEW)

    # --- 补丁 2：插入 RadiusScanQueryDist（锚点 = 函数头注释首行）
    if txt.count(ANCHOR_FN) != 1:
        print('FATAL: 函数头注释锚点命中 %d 次（应为 1）' % txt.count(ANCHOR_FN))
        return 2
    txt = txt.replace(ANCHOR_FN, HELPER.lstrip('\n') + ANCHOR_FN)

    # --- 补丁 3：RadiusScanQuery 顶部插入分派（锚点 = slot/cnt 两行）
    if txt.count(DISPATCH_OLD) != 1:
        print('FATAL: 分派锚点命中 %d 次（应为 1）' % txt.count(DISPATCH_OLD))
        return 2
    txt = txt.replace(DISPATCH_OLD, DISPATCH_NEW)

    if '\r' in txt:
        print('FATAL: 打完补丁后出现 CR')
        return 2
    with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)

    raw = open(kpath, 'rb').read()
    assert b'\r\n' not in raw and b'\r' not in raw, 'CR 泄漏'
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, '控制字符: %r' % ctrl[:8]

    print('[3] 补丁完成：%s' % KREL)
    print('    md5  = %s' % md5(kpath).upper())
    print('    字节 = %d' % len(raw))
    print('    行数 = %d' % txt.count('\n'))

    # --- 7 个文件必须与 v218 逐字节相同
    print('[4] 逐字节核对另外 7 个文件：')
    bad = 0
    for dirpath, _dirnames, filenames in os.walk(DST):
        for fn in filenames:
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, DST).replace('\\', '/')
            if rel == KREL:
                continue
            same = open(p, 'rb').read() == open(os.path.join(SRC, rel), 'rb').read()
            print('    %-28s %s  %s' % (rel, md5(p).upper(), 'SAME' if same else 'DIFF!!'))
            if not same:
                bad += 1
    print('[5] 7 文件中不同的数量 = %d（必须为 0）' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
