# -*- coding: utf-8 -*-
"""
v2211-us4-qacap —— 生成脚本（唯一变量：`bstar` 先过 kernel 的 `qa` 取整再折算核数）
血统：ops/radius/v2202-c5-cidfold（父包，逐字节除本包唯一变量外不变）
用法：python -X utf8 -B build/v2211_make.py
纪律：src==parent 时整目录复制；只改 op_host/radius.cpp 的 v2098 `bstar` 块；
      写盘 newline='\n'（Windows 上必须显式，否则 CRLF ⇒ pre_submit A6 拦）；
      每处替换断言 count==1；写完复核 CR 数 == 0。
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2202-c5-cidfold')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2211-us4-qacap')

OLD = '''            if ((m > 0) && (cap > 0)) {
                const int64_t nq0  = (m + cap - 1) / cap;      // = ceil(m/cap)
                const int64_t bstar = (m + nq0 - 1) / nq0;     // = ceil(m/nq0) \u21d2 ceil(m/bstar) == nq0
                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }
            }
'''

NEW = '''            // ===== [v2211 \u00b7 \u552f\u4e00\u53d8\u91cf] `bstar` \u5fc5\u987b\u5148\u8fc7 kernel \u7684 `qa` \u53d6\u6574\u518d\u6298\u7b97\u6838\u6570 =====
            //   kernel L5767-L5774\uff08`kAli` \u652f\uff09\uff1a`q0 = \u2308\u230am\u00b7bid/bn\u230b/qa\u2309\u00b7qa`\u3001`q1 = \u2308\u230am\u00b7(bid+1)/bn\u230b/qa\u2309\u00b7qa`
            //   \u21d2 \u6bcf\u6838**\u771f\u5b9e**\u6700\u5927\u67e5\u8be2\u6570\u662f `span = qa\u00b7\u2308\u2308m/bn\u2309/qa\u2309`\uff0c\u4e0d\u662f `\u2308m/bn\u2309`\u3002
            //   v2098 \u7684 `bstar = \u2308m/\u2308m/cap\u2309\u2309` \u7528\u7684\u662f\u540e\u8005 \u21d2 `qa > 1` \u65f6\u90a3 `cap` \u4e2a\u6838\u91cc\u6709
            //   `cap \u2212 \u2308m/span\u2309` \u4e2a\u6ee1\u8db3 `q0 == q1`\uff0c\u5728 kernel L5791 \u5904**\u7acb\u5373 return**\uff08\u96f6\u67e5\u8be2\u3001\u96f6\u5de5\u4f5c\uff09\u3002
            //   \u672c\u5305\u6539\u7528 `span` \u6298\u7b97 \u21d2 \u53ea\u5220\u6389\u8fd9\u4e9b**\u5df2\u8bc1\u660e\u96f6\u5de5\u4f5c**\u7684\u5757\uff0c\u6d3b\u52a8\u6838\u7684 `[q0,q1)` \u9010\u6761\u4e0d\u53d8\u3002
            //   `qa` \u4e0e kernel L5729 \u9010\u5b57\u540c\u5f0f\uff1b`k % 8 == 0`\uff08`kAli == false`\uff09\u65f6 kernel \u6839\u672c\u4e0d\u53d6\u6574 \u21d2 qa = 1
            //   \u21d2 **c1/c7 \u53ca\u5168\u90e8 `k % 8 == 0` \u7684\u5f62\u72b6 bstar \u4e0e v2098 \u540c\u503c\uff08\u9010\u5b57\u8282 no-op\uff09**\u3002
            const bool kAliH = ((k & 7LL) != 0LL);
            const int64_t qaH = (!kAliH) ? 1LL
                              : (((k & 3LL) == 0LL) ? 1LL : (((k & 1LL) == 0LL) ? 2LL : 4LL));
            if ((m > 0) && (cap > 0)) {
                const int64_t nq0 = (m + cap - 1) / cap;                     // = ceil(m/cap)
                int64_t span = nq0;   // \u9ed8\u8ba4 = v2098 \u539f\u5f0f\uff08`k % 8 == 0` \u6216\u8584\u8def\u5f84\u8fdb\u4e0d\u53bb\u65f6\u7684**\u552f\u4e00**\u6b63\u786e\u6298\u7b97\u5f0f\uff09
                if (kAliH) {
                    const int64_t spanQ  = qaH * ((nq0 + qaH - 1) / qaH);    // = \u6bcf\u6838\u771f\u5b9e\u6700\u5927\u67e5\u8be2\u6570
                    const int64_t bstarQ = (m + spanQ - 1) / spanQ;          // = ceil(m/spanQ)
                    //   \u53ea\u5728\u8fd9\u6761\u8584\u8def\u5f84**\u4ecd\u4f1a\u8fdb\u5f97\u53bb**\u65f6\u624d\u7528 spanQ\uff08\u5426\u5219\u9000\u56de\u539a\u8def\u5f84\u65f6\u6bcf\u6838\u67e5\u8be2\u6570\u52a0\u500d = \u8d1f\u6536\u76ca\uff09\uff1a
                    //   kernel \u5165\u53e3\u7684 `n/kk` \u95f8 + `ze & 3` + `maxNq\u00b7kpad0 <= 1024` + \u6bcf\u6838 `nq` \u5bb9\u91cf\u95f8\u3002
                    const int64_t kpad0H = ((k + 7LL) & ~7LL);
                    const int64_t maxNqH = ((m + bstarQ - 1) / bstarQ) + qaH; // = kernel L5775 \u540c\u5f0f
                    const bool thinOK = (k > 0) && (k <= 64) && (n >= 64) && (n <= 2048) &&
                                        (((m * k) & 3LL) == 0LL) && (spanQ <= 16LL) &&
                                        (spanQ * kpad0H <= 1024LL) && (maxNqH * kpad0H <= 1024LL);
                    if (thinOK) { span = spanQ; }
                }
                const int64_t bstar = (m + span - 1) / span;                 // = ceil(m/span)
                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }
            }
'''


def main():
    if not os.path.isdir(PARENT):
        sys.exit('parent missing: ' + PARENT)
    if os.path.isdir(DST):
        print('dst exists, removing:', DST)
        for d, _, fs in os.walk(DST):
            for f in fs:
                os.remove(os.path.join(d, f))
        shutil.rmtree(DST)
    shutil.copytree(PARENT, DST)
    # copytree 不带 NOTES.md 覆盖问题：父包 NOTES.md 被复制，本包写自己的
    hp = os.path.join(DST, 'op_host', 'radius.cpp')
    s = open(hp, encoding='utf-8', newline='').read()
    assert s.count(OLD) == 1, 'host anchor count=%d' % s.count(OLD)
    s2 = s.replace(OLD, NEW)
    assert s2 != s
    open(hp, 'w', encoding='utf-8', newline='\n').write(s2)
    raw = open(hp, 'rb').read()
    assert raw.count(b'\r') == 0, 'CR in host'
    # 其余三文件必须与父包逐字节相同
    import hashlib

    def md5(p):
        return hashlib.md5(open(p, 'rb').read()).hexdigest()

    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a, b = md5(os.path.join(PARENT, rel)), md5(os.path.join(DST, rel))
        assert a == b, ('kernel-side file must be identical: %s %s %s' % (rel, a, b))
        print('identical', rel, a)
    print('host md5 parent', md5(os.path.join(PARENT, 'op_host/radius.cpp')))
    print('host md5 new   ', md5(hp))
    tot = 0
    for d, _, fs in os.walk(DST):
        for f in fs:
            if f.endswith('.cpp') or f.endswith('.h'):
                tot += os.path.getsize(os.path.join(d, f))
    print('4-file total (cpp/h, incl NOTES excluded):', tot)


if __name__ == '__main__':
    main()
