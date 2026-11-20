# -*- coding: utf-8 -*-
"""[v228] 单变量补丁：候选点数组 x -> y（唯一语义改动）。

    改 4 类东西，全部在 op_kernel/radius.cpp：
      1) 文件头加一段 [v228] 声明（注释，说明本块覆盖 C2/C7 的候选数组口径）；
      2) RadiusScanQuery：候选基址形参 xbase -> cbase（纯重命名，5 处调用点）；
         扫描起点 j 从 "j = xb" 改成 "s = xb % xe, j = s"；环绕折返点从 xb 改成 s；
      3) RadiusRunRange：候选池大小 xe 从 a.n（x 的点数）改成 a.m（y 的点数），两处；
         传给 ScanQuery 的候选基址从 a.x 改成 a.y；
      4) RadiusCoreArgs::m 的注释（说明它同时是 y 点数 / 候选池大小）。

    刻意**不改**：ignore_same 的剔除判据 (j - xb) == (i - yb)（xb 仍是 ptr_x[b] 原值）、
    b 的 ptr_y 二分、row0 = i、未命中 (-1,-1)、d2 <= r2、fp32 累加、4 点展开。

    用法：python build/_v228_02_patch.py
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KER = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'op_kernel', 'radius.cpp')
LOG = os.path.join(ROOT, 'build', '_v228_02_patch.log')

# (说明, old, new, 期望命中次数)
EDITS = [
    ('header: [v228] 单变量声明块',
     '//   C8 out 是 int64，(2, E) 行主序 ⇒ row0 在 [0,E)，row1 在 [E,2E)\n//\n',
     '//   C8 out 是 int64，(2, E) 行主序 ⇒ row0 在 [0,E)，row1 在 [E,2E)\n//\n'
     '// [v228] 单变量改动（相对 v218-wrapscan）：**候选点数组 x -> y**。\n'
     '//   查询仍是第 i 个 y 点，但距离算 ||y[j] - y[i]||²（候选下标 j 也落在 y 上）、\n'
     '//   候选池大小 = m、row1 写全局 **y** 号。环绕扫描的起点 = ptr_x[b] % m\n'
     '//   （ptr_x[b] 可能 > m）。本块覆盖 C2/C7 里"候选是 x"的口径。\n'
     '//   除此之外逐字照抄 v218：b 仍由 ptr_y 二分、row0 = i、未命中 (-1,-1)、\n'
     '//   ignore_same 的剔除判据仍是 (j - ptr_x[b]) == (i - ptr_y[b]) 的同一形式。\n'
     '//\n', 1),
    ('struct: m 的注释（同时是 y 点数 / 候选池大小）',
     '    int64_t m;        // 查询总数\n',
     '    int64_t m;        // 查询总数（= y 的点数；[v228] 也是候选池的大小）\n', 1),
    ('ScanQuery: 函数头注释 + 候选基址形参改名',
     '// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，\n'
     '// 剩下的槽位填 (-1,-1)。\n'
     'template <int DD, bool FP16>\n'
     '__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,\n'
     '                                       __gm__ uint8_t *xbase,\n',
     '// 一条查询的完整扫描：[v228] 候选池 = 候选数组的前 xe 个点，起点 s = xb % xe，\n'
     '// 从 s 起**环绕**扫一圈（先 [s, xe)，再 [0, s)），收满 k 就停，剩下的槽位填 (-1,-1)。\n'
     '//   xb 仍是 ptr_x[b] 的**原始值**（ignSame 判据要用它，见下面），只有扫描起点取模\n'
     '//   ⇒ ptr_x[b] >= xe 时不越界；v218 的 xb < n == xe ⇒ s == xb，逐位不变。\n'
     'template <int DD, bool FP16>\n'
     '__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,\n'
     '                                       __gm__ uint8_t *cbase,\n', 1),
    ('ScanQuery: 起点取模（j = xb -> s = xb % xe, j = s）',
     '    if (r2 > 0.0f) {\n        int64_t j = xb;\n',
     '    if (r2 > 0.0f) {\n'
     '        // [v228] 扫描起点取模：xe = 候选点数（v228 是 y 的 m 个），xb 可能 >= xe。\n'
     '        const int64_t t0 = (xe > 0) ? (xb % xe) : 0;\n'
     '        const int64_t s = (t0 < 0) ? (t0 + xe) : t0;   // 只防御非法负 ptr\n'
     '        int64_t j = s;\n', 1),
    ('ScanQuery: 环绕注释块（n -> xe，xb -> s）',
     '        // [v218] 环绕扫描（wrapscan）：扫描序 = xb, xb+1, …, n-1, 0, 1, …, xb-1。\n'
     '        //   pass 0 扫第一段 [xb, xe)（seg 开时 xe == n），pass 1 接第二段 [0, xb)；\n'
     '        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是\n'
     '        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。\n'
     '        //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。\n'
     '        //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。\n',
     '        // [v228] 环绕扫描（wrapscan）：扫描序 = s, s+1, …, xe-1, 0, 1, …, s-1，\n'
     '        //   其中 xe = 候选点数（v228 是 y 的 m 个点），s = xb % xe。\n'
     '        //   pass 0 扫第一段 [s, xe)（seg 开时 xe == m），pass 1 接第二段 [0, s)；\n'
     '        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是\n'
     '        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。\n'
     '        //   两段合起来正好覆盖全部 xe 个候选点（池拉满），只是顺序从 s 起。\n'
     '        //   s == 0（seg 关 / 批号越界 / xb 是 xe 的整数倍）⇒ 第二段长度 0、空转。\n', 1),
    ('ScanQuery: 折返点 jend 第二段 xb -> s',
     '            const int64_t jend = (pass == 0) ? xe : xb;\n',
     '            const int64_t jend = (pass == 0) ? xe : s;\n', 1),
    ('ScanQuery: 候选基址 5 处调用点 xbase -> cbase',
     '(xbase, j', '(cbase, j', 5),
    ('RunRange: 默认候选池 xe = a.n -> a.m',
     '        int64_t xb = 0;\n        int64_t xe = a.n;\n',
     '        int64_t xb = 0;\n'
     '        int64_t xe = a.m;      // [v228] 候选池 = y 的点数 m（v218 这里是 a.n = x 点数）\n', 1),
    ('RunRange: seg 分支候选池 xe = a.n -> a.m',
     '                xb = a.px[b];\n'
     '                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾\n',
     '                xb = a.px[b];\n'
     '                xe = a.m;          // [v228] 候选池 = y 的全部 m 个点（起点在 ScanQuery 取模）\n', 1),
    ('RunRange: 候选基址 a.x -> a.y',
     '        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);\n',
     '        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.y, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);\n', 1),
    ('ScanQuery: 第二段复位处注释（xb -> s）',
     '            j = 0;   // [v218] 第二段 [0, xb) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）\n',
     '            j = 0;   // [v228] 第二段 [0, s) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）\n', 1),
]


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest()


def main():
    with open(KER, 'rb') as fh:
        raw = fh.read()
    assert b'\r\n' not in raw, '补丁前就有 CRLF'
    text = raw.decode('utf-8')
    before = text
    buf = []
    for i, (desc, old, new, want) in enumerate(EDITS):
        got = text.count(old)
        buf.append('[%02d] %s' % (i + 1, desc))
        buf.append('     old 出现 %d 次（期望 %d）' % (got, want))
        assert got == want, '第 %d 处 old 出现 %d 次，期望 %d' % (i + 1, got, want)
        text = text.replace(old, new)
    assert text != before
    # 补丁后体检：LF-only + 无控制字符
    data = text.encode('utf-8')
    assert b'\r\n' not in data, '补丁后出现 CRLF'
    ctrl = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, '补丁后出现控制字符: %r' % ctrl[:8]
    with open(KER, 'wb') as fh:
        fh.write(data)
    buf.append('')
    buf.append('before md5=%s bytes=%d lines=%d'
               % (hashlib.md5(before.encode('utf-8')).hexdigest().upper(),
                  len(before.encode('utf-8')), before.count('\n')))
    buf.append('after  md5=%s bytes=%d lines=%d'
               % (hashlib.md5(data).hexdigest().upper(), len(data), text.count('\n')))
    buf.append('CRLF=%d  控制字符=%d' % (data.count(b'\r\n'), len(ctrl)))
    txt = '\n'.join(buf) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(txt)
    print(txt, end='')
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
