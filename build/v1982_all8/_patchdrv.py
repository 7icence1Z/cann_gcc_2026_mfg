import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v1982_all8/drv1982.cpp'
s = io.open(p, encoding='utf-8', newline='').read()
def one(old, new, tag):
    global s
    n = s.count(old)
    assert n == 1, (tag, n)
    s = s.replace(old, new)
one("""    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);
    __gm__ int64_t *base = big.data() + PAD + off8 / 8;""",
    """    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 16), 424242);
    // o0 必须 64 B 对齐（`RadiusUbDirect` 的入口闸逐字检查 `o0 & 63`）：`vector<int64_t>`
    //   只保证 16 B ⇒ 把基址抬到 64 B，记下抬了几格（`skew ∈ [0,8)`），后面所有偏移都加它。
    const uint64_t addr0 = (uint64_t)(uintptr_t)big.data();
    const int64_t skew = (int64_t)((((addr0 + 63ull) & ~63ull) - addr0) >> 3);
    const int64_t PADB = PAD + skew;
    __gm__ int64_t *base = big.data() + PADB + off8 / 8;""", 'alloc')
n = s.count('(size_t)(PAD + ')
assert n >= 6, n
s = s.replace('(size_t)(PAD + ', '(size_t)(PADB + ')
s = s.replace('big[(size_t)k] != 424242', 'big[(size_t)(skew + k)] != 424242')
assert 'big[(size_t)(skew + k)]' in s
assert 'PADB + 2 * E + 8 + k' in s
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched, PAD+ occurrences:', n)
