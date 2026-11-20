# -*- coding: utf-8 -*-
"""r4_03 第 3 轮：dump 移到"空槽收尾"之后（收尾会把整个 o0 抹成 -1），pref 提到函数作用域。"""
import io

p = r'build\devlab\research\c4\r4_03_packprobe.sh'
s = io.open(p, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


# 1) pref 提到块循环之前，并去掉块内的 o21
rep("""            const uint32_t Q8 = 8u;
            uint32_t nq = (m < 64u) ? m : 64u;
            const int32_t  dsh = (mode == 21u) ? 1 : 0;
            // mode 22 = 编译期常量槽（lead 的退路分支）：dst 恒为 t8*256，不用任何运行期偏移
            const int32_t  o21 = (mode == 22u) ? 2100 : 0;
            for (uint32_t qb = 0u; qb + Q8 <= nq; qb += Q8) {
                uint32_t pref[9];
                pref[0] = 0u;""",
    """            const uint32_t Q8 = 8u;
            uint32_t nq = (m < 64u) ? m : 64u;
            const int32_t  dsh = (mode == 21u) ? 1 : 0;
            for (uint32_t qb = 0u; qb + Q8 <= nq; qb += Q8) {
                pref[0] = 0u;""", 'hoist')

# 2) 删掉块内的 dump（它会被收尾抹掉）
rep("""                if (nbase == 0 && qb == 0u) {
                    for (int32_t s = 0; s < 2048; ++s) {
                        p0[o21 + s] = (int64_t)pk.GetValue(s);
                    }
                    for (int32_t u = 0; u < 9; ++u) { p0[o21 + 2048 + u] = (int64_t)pref[u]; }
                }
""", "", 'rmdump')

# 3) pref 声明到块循环前
rep("""    for (int64_t nbase = 0; nbase < ntot; nbase += (int64_t)NB) {""",
    """    uint32_t pref[9];            // mode 20/22 的段前缀和（dump 在收尾之后做）
    for (int64_t nbase = 0; nbase < ntot; nbase += (int64_t)NB) {""", 'declpref')

# 4) dump 挪到空槽收尾之后
rep("""    if (sinkf == -777.0f) { p1[0] = (int32_t)-1; }""",
    """    // ---- mode 20/22 的诊断 dump：必须在空槽收尾之后（收尾会把整个 o0 抹成 -1）----
    if (mode == 20u || mode == 22u) {
        const int32_t ob = (mode == 22u) ? 2100 : 0;
        for (int32_t s = 0; s < 2048; ++s) { p0[ob + s] = (int64_t)pk.GetValue(s); }
        for (int32_t u = 0; u < 9; ++u) { p0[ob + 2048 + u] = (int64_t)pref[u]; }
    }
    if (sinkf == -777.0f) { p1[0] = (int32_t)-1; }""", 'dumpend')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
