# -*- coding: utf-8 -*-
# =====================================================================
# [v1997 私有 shim 生成器]  从 `build/v1932_sort32/shim_sort32.h`（冻结区，一个字节都不改）
#   派生 `build/v1997_sort32/shim1997.h`，只做两件事：
#
#   ① **把 `MrgSortSrcList` 的成员名改回官方口径 `src1..src4`。**
#      原 shim 里叫 `src0..src3`，而官方文档逐字两次给出的是：
#        template <typename T> struct MrgSortSrcList {
#            LocalTensor<T> src1; LocalTensor<T> src2; LocalTensor<T> src3; LocalTensor<T> src4; };
#      出处（本机亲自 web_fetch 取正文核对）：
#        https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/MrgSort.html
#      官方调用示例也写 `srcList.src1 = workLocal[0]; ... srcList.src4 = workLocal[192];`
#      ⇒ 提交文件里必须是 `src1..src4`（真机口径），本地 shim 是错的，**在副本里改**。
#      同一页还确认了两件本炮依赖的事：`MrgSort` 在 **Atlas A2 系列**上「支持」；
#      `elementLengths` 单位是 8 B（一个 (score,index) 对），dst 需 32 B 对齐、src 需 8 B 对齐。
#
#   ② **把 `Sort32` 的对齐检查收紧到官方口径**（原 shim 只查 32 B）：
#        官方 Sort32 页：dst 32 B 对齐；**每次迭代** src0 跳 128 B、src1 跳 128 B、dst 跳 256 B；
#        且「每次迭代输入 src0 要求 128B(float) 对齐，src1 要求 128B 对齐，输出 dst 要求 256B 对齐」。
#        出处：https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/Sort32.html
#      ⇒ 本地就炸掉，别等真机 `507035`。
#
# 用法: python -B build/v1997_sort32/mk_shim.py
# =====================================================================
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')
DST = os.path.join(ROOT, 'build', 'v1997_sort32', 'shim1997.h')

with io.open(SRC, encoding='utf-8', newline='') as f:
    s = f.read()

# ---- ① 成员改名 ------------------------------------------------------
old = """template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
};"""
new = """template <typename T>
struct MrgSortSrcList {   // [v1997] 官方口径（src1..src4），见 mk_shim.py 头注释
    __aicore__ MrgSortSrcList() {}
    __aicore__ MrgSortSrcList(const LocalTensor<T> &a1, const LocalTensor<T> &a2,
                              const LocalTensor<T> &a3, const LocalTensor<T> &a4) {
        src1 = a1[0]; src2 = a2[0]; src3 = a3[0]; src4 = a4[0];
    }
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
    LocalTensor<T> src4;
};"""
assert s.count(old) == 1
s = s.replace(old, new)

old = "const LocalTensor<T> *sl[4] = {&srcList.src0, &srcList.src1, &srcList.src2, &srcList.src3};"
new = "const LocalTensor<T> *sl[4] = {&srcList.src1, &srcList.src2, &srcList.src3, &srcList.src4};"
assert s.count(old) == 1
s = s.replace(old, new)

# ---- ② Sort32 对齐口径 -------------------------------------------------
old = """    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("Sort32.dstAlign32", ShimUbOff(dst), 32); return; }
    if ((ShimUbOff(src0) % 32) != 0) { ShimViol("Sort32.srcAlign32", ShimUbOff(src0), 32); return; }"""
new = """    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("Sort32.dstAlign32", ShimUbOff(dst), 32); return; }
    if ((ShimUbOff(src0) % 32) != 0) { ShimViol("Sort32.srcAlign32", ShimUbOff(src0), 32); return; }
    if ((ShimUbOff(src1) % 32) != 0) { ShimViol("Sort32.src1Align32", ShimUbOff(src1), 32); return; }
    // [v1997] 官方文档的**逐迭代**对齐要求（repeatTime>1 时才额外生效）
    if (repeatTime > 1) {
        if ((ShimUbOff(dst) % 256) != 0) { ShimViol("Sort32.dstAlign256", ShimUbOff(dst), 256); return; }
        if ((ShimUbOff(src0) % 128) != 0) { ShimViol("Sort32.src0Align128", ShimUbOff(src0), 128); return; }
        if ((ShimUbOff(src1) % 128) != 0) { ShimViol("Sort32.src1Align128", ShimUbOff(src1), 128); return; }
    }"""
assert s.count(old) == 1
s = s.replace(old, new)

assert 'srcList.src0' not in s
assert s.count('&srcList.src4') == 1
with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)
print('OK %s  %d B  CRLF=%d' % (os.path.relpath(DST, ROOT), len(s.encode('utf-8')),
                                s.count('\r\n')))
