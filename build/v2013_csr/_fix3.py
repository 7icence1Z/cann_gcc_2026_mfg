import io

T = 'build/v2013_csr/test_csr40.py'
s = io.open(T, encoding='utf-8', newline='').read()

old = """#include <thread>
#include <mutex>
#include <condition_variable>"""
new = """#include <thread>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include <chrono>"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """// ---- 宿主栅栏：等价于 AscendC::SyncAll()（40 个线程到齐才放行）----
struct HostBar {"""
new = """static std::atomic<int> g_stage[40];   // 0=进 CSR 前 1=CSR 返回 ok 2=回退跑完
// ---- 宿主栅栏：等价于 AscendC::SyncAll()（40 个线程到齐才放行）----
//   带 5 s 超时：**栅栏数在 40 核上不一致**会变成死锁（真机上是 cpu_timeout），
//   本地必须把它变成一条带诊断的失败，而不是让整套件挂死。
struct HostBar {"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        cv.wait(lk, [&] { return g != gen; });"""
new = """        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(5), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d stage=", g, cnt, n);
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }
            std::fprintf(stderr, "\\n");
            std::fflush(stderr);
            std::_Exit(8);
        }"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """                nqv[t] = a2.q1 - a2.q0;
                bool ok = false;"""
new = """                nqv[t] = a2.q1 - a2.q0;
                g_stage[t].store(0);
                bool ok = false;"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """                okv[t] = ok ? 1 : 0;
                if (!ok) {   // 与 Process() 同构：一致回退到出厂标量链"""
new = """                okv[t] = ok ? 1 : 0;
                g_stage[t].store(ok ? 1 : 0) ;
                if (!ok) {   // 与 Process() 同构：一致回退到出厂标量链"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """                        if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
                    }
                }
            });"""
new = """                        if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
                    }
                    g_stage[t].store(2);
                }
            });"""
assert s.count(old) == 1
s = s.replace(old, new)

io.open(T, 'w', encoding='utf-8', newline='\n').write(s)
print('instrumented test_csr40.py')
