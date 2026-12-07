#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一次性补丁：给 gen_shim.py 增加 32 B 对齐驱动缓冲（本地镜像真机输出张量的对齐）。"""
import io

P = 'build/v1932_sort32/gen_shim.py'
s = io.open(P, encoding='utf-8', newline='').read()

A1 = 'DRV_ST3_ANCHOR = '
i = s.index('\n' + A1)
ADD_ANCHOR = (
    "DRV_ALIGN_DEF_ANCHOR = 'static int g_fail = 0;\\n'\n"
    "DRV_BIG_ANCHOR = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);\\n'\n"
    "DRV_OUT_ANCHOR = '    std::vector<int64_t> out;\\n'\n"
    "DRV_SIG_ANCHOR = 'static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,\\n'\n"
)
if 'DRV_ALIGN_DEF_ANCHOR' not in s:
    s = s[:i + 1] + ADD_ANCHOR + s[i + 1:]

B = '\n\ndef rd(p):'
BLK = '''
DRV_ALIGN_DEF_BLOCK = \'\'\'// [v1932] 32 B 对齐的 int64 缓冲（本地镜像真机）：真机输出张量 512 B 对齐，
//   而 std::vector 的堆块只有 16 B 对齐 ⇒ 手臂的「写基址 32 B 对齐」闸（G14，真机红线）
//   会按堆地址随机过/拒（实测 argc 少一个字符就翻脸）。这里让本地镜像也对齐，
//   否则那道闸在本地**不可判**。E 是 kk 的倍数、kk%4==0 ⇒ o1 = o0 + E 仍是 32 B 倍数。
template <class T, size_t A>
struct V1932AlignedAlloc {
    typedef T value_type;
    V1932AlignedAlloc() {}
    template <class U> V1932AlignedAlloc(const V1932AlignedAlloc<U, A> &) {}
    T *allocate(size_t cnt) {
        size_t bytes = cnt * sizeof(T);
        void *q = _aligned_malloc(bytes ? bytes : A, A);
        if (!q) { throw std::bad_alloc(); }
        return reinterpret_cast<T *>(q);
    }
    void deallocate(T *q, size_t) { _aligned_free(q); }
    template <class U> bool operator==(const V1932AlignedAlloc<U, A> &) const { return true; }
    template <class U> bool operator!=(const V1932AlignedAlloc<U, A> &) const { return false; }
};
typedef std::vector<int64_t, V1932AlignedAlloc<int64_t, 64> > OutVec;
static int g_fail = 0;\'\'\'
'''
if 'DRV_ALIGN_DEF_BLOCK' not in s:
    j = s.index(B)
    s = s[:j] + BLK + s[j:]

OLD = '    drv2 = drv.replace(DRV_RESET_ANCHOR, DRV_RESET_BLOCK)'
NEW = (
    "    once(drv, DRV_ALIGN_DEF_ANCHOR, 'drv g_fail')\n"
    "    once(drv, DRV_BIG_ANCHOR, 'drv big 缓冲')\n"
    "    once(drv, DRV_OUT_ANCHOR, 'drv out 缓冲')\n"
    "    once(drv, DRV_SIG_ANCHOR, 'drv run_one 签名')\n"
    "    drv = drv.replace(DRV_ALIGN_DEF_ANCHOR, DRV_ALIGN_DEF_BLOCK)\n"
    "    drv = drv.replace(DRV_BIG_ANCHOR, '    OutVec big((size_t)(2 * E + 2 * PAD), 424242);\\n')\n"
    "    drv = drv.replace(DRV_OUT_ANCHOR, '    OutVec out;\\n')\n"
    "    drv = drv.replace(DRV_SIG_ANCHOR,\n"
    "                      'static void run_one(CaseIn &c, OutVec &out, int64_t bn, int64_t qblk,\\n')\n"
    "    drv2 = drv.replace(DRV_RESET_ANCHOR, DRV_RESET_BLOCK)"
)
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)

# <malloc.h> 供 _aligned_malloc / _aligned_free
OLD2 = "OUT_DRV = os.path.join(HERE, 'drv1932.cpp')"
assert s.count(OLD2) == 1
# 在生成的 drv 文本里补 include：用 drv 侧的 include 锚点替换
INC_ANCHOR = "    once(drv, DRV_ALIGN_DEF_ANCHOR, 'drv g_fail')"
if 'DRV_INC_ANCHOR' not in s:
    s = s.replace(INC_ANCHOR,
                  "    once(drv, DRV_INC_ANCHOR, 'drv include cstring')\n"
                  "    drv = drv.replace(DRV_INC_ANCHOR, DRV_INC_ANCHOR + '#include <malloc.h>\\n')\n"
                  + INC_ANCHOR)
    s = s.replace("DRV_ALIGN_DEF_ANCHOR = 'static int g_fail = 0;\\n'",
                  "DRV_ALIGN_DEF_ANCHOR = 'static int g_fail = 0;\\n'\n"
                  "DRV_INC_ANCHOR = '#include <cstring>\\n'")

assert '\r' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('PATCHED gen_shim.py')
