import io

T = 'build/v2013_csr/test_csr40.py'
s = io.open(T, encoding='utf-8', newline='').read()

old = """    void wait() {
        std::unique_lock<std::mutex> lk(mu);"""
new = """    int genNow() { std::unique_lock<std::mutex> lk(mu); return gen; }
    void wait() {
        std::unique_lock<std::mutex> lk(mu);"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """static std::atomic<int> g_stage[40];   // 0=进 CSR 前 1=CSR 返回 ok 2=回退跑完"""
new = """static std::atomic<int> g_stage[40];   // 0=进 CSR 前 1=CSR 返回 ok 2=回退跑完
static std::atomic<int> g_gen[40];     // 该线程返回时栅栏已完成的代数（定位"在哪道屏障之后回退"）"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d stage=", g, cnt, n);
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }"""
new = """            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d stage=", g, cnt, n);
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }
            std::fprintf(stderr, " retgen=");
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_gen[i].load()); }"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """                okv[t] = ok ? 1 : 0;
                g_stage[t].store(ok ? 1 : 0) ;"""
new = """                okv[t] = ok ? 1 : 0;
                g_gen[t].store(g_bar.genNow());
                g_stage[t].store(ok ? 1 : 0) ;"""
assert s.count(old) == 1
s = s.replace(old, new)

io.open(T, 'w', encoding='utf-8', newline='\n').write(s)
print('gen tracking added')
