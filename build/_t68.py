# -*- coding: utf-8 -*-
import io
P = r"build\laneprobe.py"
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t
old1 = "'static long long g_n_op[16] = {0};\\n')"
new1 = ("'static long long g_n_op[16] = {0};\\n'\n"
        "    '// Gather 一共铺了多少 lane（用来减去 shim 标量模拟冒充的部分）\\n'\n"
        "    'static long long g_n_gl = 0;\\n')")
assert t.count(old1) == 1
t = t.replace(old1, new1)
old2 = "' __atomic_fetch_add(&g_n_op[8], 1LL, __ATOMIC_RELAXED);   //'),"
new2 = ("' __atomic_fetch_add(&g_n_op[8], 1LL, __ATOMIC_RELAXED);'\n"
        "         ' __atomic_fetch_add(&g_n_gl, (long long)count, __ATOMIC_RELAXED);   //'),")
assert t.count(old2) == 1
t = t.replace(old2, new2)
old3 = '        g_n_lane, g_n_vec, g_n_gath, g_n_gmsk, g_n_cmp, g_n_cvi, g_n_dc);\\n"'
new3 = ('        g_n_lane, g_n_vec, g_n_gath, g_n_gmsk, g_n_cmp, g_n_cvi, g_n_dc);\\n"\n'
        "    '    fprintf(stderr, \"GLANES gl=%lld\\\\n\", g_n_gl);\\n'")
assert t.count(old3) == 1, t.count(old3)
t = t.replace(old3, new3)
b = t.encode("utf-8")
io.open(P, "wb").write(b)
import hashlib
t2 = io.open(P, encoding="utf-8", newline="").read()
print("%d B %d 行 CRLF=%d md5=%s" % (len(b), t2.count("\n"), t2.count("\r\n"), hashlib.md5(b).hexdigest()))
