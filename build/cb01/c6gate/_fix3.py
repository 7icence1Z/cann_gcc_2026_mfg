import io, sys
sys.stdout.reconfigure(encoding="utf-8")
p = r"build/cb01/c6gate/cov.py"
s = io.open(p, encoding="utf-8", newline="").read()

# 1) 两套格式：chunk 级（每次 chunk 必发，不含 rowOK）与块级（含 rowOK）
s = s.replace('''#define CHUNK_FMT "[C6G] chunk qs0=%lld qs1=%lld qb=%lld nq=%lld nslot=%lld bs=%d burst=%d" \\
                  " seg=%d ign=%d sg=%d k=%lld ntab=%lld wok=%d aln=%d rok=%d nb=%lld\\n"''',
'''#define CHUNK_FMT "[C6G] chunk qs0=%lld qs1=%lld qb=%lld nq=%lld nslot=%lld bs=%d burst=%d" \\
                  " seg=%d ign=%d sg=%d k=%lld ntab=%lld wok=%d aln=%d rem=%lld nb=%lld\\n"
#define ROK_FMT "[C6G] rok qs0=%lld qs1=%lld qb=%lld nq=%lld rok=%d mb=%lld\\n"''')

# 2) chunk 级探针插在 q 初始化之后、块循环之前（L1218 前）—— 每次 chunk 必发
s = s.replace("""    (1305, 'if (qfl.GetValue((uint32_t)q) != 0u) { continue; }', '                { ++GI(1); }'),""",
"""    (1217, '}',
     '        { std::fprintf(stderr, CHUNK_FMT, (long long)qs0, (long long)qs1, (long long)qbase,'
     ' (long long)nq, (long long)nslot, (int)bs, (int)sk.burst, (int)a.seg, (int)a.ignSame,'
     ' (int)segGate, (long long)a.k, (long long)ntab, (int)wOK,'
     ' (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (long long)remain, (long long)NB);'
     ' ++GI(0); }'),
    (1305, 'if (qfl.GetValue((uint32_t)q) != 0u) { continue; }', '                { ++GI(1); }'),""")

# 3) 块级探针改成 ROK_FMT（真实 rowOK 变量，只在有块访问时发）
s = s.replace("""    (1301, '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);',
     '            { std::fprintf(stderr, CHUNK_FMT, (long long)qs0, (long long)qs1, (long long)qbase,'
     ' (long long)nq, (long long)nslot, (int)bs, (int)sk.burst, (int)a.seg, (int)a.ignSame,'
     ' (int)segGate, (long long)a.k, (long long)ntab, (int)wOK,'
     ' (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (int)rowOK, (long long)NB);'
     ' ++GI(0); }'),""",
"""    (1301, '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);',
     '            { std::fprintf(stderr, ROK_FMT, (long long)qs0, (long long)qs1, (long long)qbase,'
     ' (long long)nq, (int)rowOK, (long long)remain); ++GI(18); }'),""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
