# -*- coding: utf-8 -*-
"""v2169 对齐故障注入探针 —— 把"真机才知道的 32 B 对齐限制"变成本地可测断言。

背景（T51 / v2166 真机 `ACL error 507015` = 设备内存访存错误）：
  本仓自己的真机记录（`FACTS.md` L5288、§63.2，`AGENTS.md` §0.5 第 5 条）把两条限制记成**原则性**的：
    (R1) `DataCopyPad` 的 **GM 基址必须 32 B 对齐**（"长度够但基址非 32 B 对齐"是已记录的限制）；
    (R2) GM→UB 的 `DataCopyPad` 在 `blockLen < 32 且 blockCount > 1` 时**一律语义错**。
  而 `build/v2098_us4/shim2098.h` 的 `DataCopyPad` 是**逐元素标量拷贝**，对 R1/R2 零校验
  ⇒ 本地永远全绿（`AGENTS.md` §4 第 1 条：本地 hostsim 没有对齐规则）。

本脚本不碰任何冻结文件：它在**内存里**给 shim 的 `DataCopyPad` 打上
  `RadiusAlnRec(kind, gmBase, blockLen, blockCount)`
签名记录器，把每一次 GM→UB / UB→GM 的 `(基址%32, 长度%32, blockCount, blockLen)` 记下来，
程序退出时按**签名去重**打印。于是"哪一族 GM 基址不合法"变成一条读数而不是一次阅读。

判据：
  kind=1（GM→UB）：非法 ⇔ `base%32 != 0`  或  `(blockCount>1 且 (blockLen<32 或 blockLen%32 != 0))`
  kind=2（UB→GM）：非法 ⇔ `base%32 != 0`（长度按 `v879` 真机 8/8 记录**允许**非 32 B 倍数）

用法：
    python -X utf8 -B build/v2169_aln_probe.py              # c6 四档（k=4/8/9/15）
    python -X utf8 -B build/v2169_aln_probe.py --all        # 走门的全套形状
退出码：0 = 无非法访存；1 = 有（打印签名表）。
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import v2166_verify as V  # noqa: E402  —— 复用已跑通的 A/B/C 三编译 + 40 核驱动

SHIM = os.path.join(V.ROOT, 'build', 'v2098_us4', 'shim2098.h')
DUMP = os.path.join(V.ROOT, 'aln_dump.txt')   # exe 的 CWD = ROOT，故 dump 落在仓库根

PREFIX = r'''
// ===================== [v2169] 对齐故障注入（本地探针，只在 submit 前门禁里活） =====================
#include <cstdio>
#include <atomic>
struct RadiusAlnSig {
    unsigned kind, bm, lm, bc, bl;   // kind / base%32 / (blockLen%32) / blockCount / blockLen
    unsigned long cnt;
};
static std::atomic<unsigned long> g_aln_bad(0);
static std::atomic<unsigned long> g_aln_all(0);
static RadiusAlnSig g_aln_tab[16];
static int g_aln_n = 0;
static std::atomic_flag g_aln_lock = ATOMIC_FLAG_INIT;

static inline void RadiusAlnRec(unsigned kind, const void *p, unsigned bl, unsigned bc)
{
    ++g_aln_all;
    const unsigned bm = (unsigned)(((unsigned long long)(::size_t)p) & 31ull);
    const unsigned lm = bl & 31u;
    bool bad = (bm != 0u);
    if (kind == 1u && bc > 1u && (bl < 32u || lm != 0u)) { bad = true; }
    if (!bad) { return; }
    ++g_aln_bad;
    while (g_aln_lock.test_and_set()) {}
    for (int i = 0; i < g_aln_n; ++i) {
        if (g_aln_tab[i].kind == kind && g_aln_tab[i].bm == bm && g_aln_tab[i].lm == lm
            && g_aln_tab[i].bc == bc && g_aln_tab[i].bl == bl) {
            ++g_aln_tab[i].cnt;
            g_aln_lock.clear();
            return;
        }
    }
    if (g_aln_n < 16) {
        RadiusAlnSig &s = g_aln_tab[g_aln_n++];
        s.kind = kind; s.bm = bm; s.lm = lm; s.bc = bc; s.bl = bl; s.cnt = 1;
    }
    g_aln_lock.clear();
}

struct RadiusAlnDump {
    ~RadiusAlnDump()
    {
        ::FILE *fp = ::fopen("aln_dump.txt", "a");
        if (!fp) { return; }
        const unsigned long bad = g_aln_bad.load(), all = g_aln_all.load();
        if (bad == 0) {
            ::fprintf(fp, "[ALN] 非法访存 0 次（共记录 %lu 次 DataCopyPad）\n", all);
            ::fclose(fp);
            return;
        }
        ::fprintf(fp, "[ALN] 非法访存 %lu 次 / 共 %lu 次 DataCopyPad：\n", bad, all);
        for (int i = 0; i < g_aln_n; ++i) {
            ::fprintf(fp, "  kind=%u base%%32=%-2u len%%32=%-2u blockCount=%-3u blockLen=%-5u x%lu\n",
                      g_aln_tab[i].kind, g_aln_tab[i].bm, g_aln_tab[i].lm,
                      g_aln_tab[i].bc, g_aln_tab[i].bl, g_aln_tab[i].cnt);
        }
        ::fclose(fp);
    }
};
static RadiusAlnDump g_aln_dump;
// ============================== 以上为注入块（全局作用域） ==============================
'''

# 两处插桩：GM->UB（kind=1，GM 在 src 侧）与 UB->GM（kind=2，GM 在 dst 侧）
HOOK_IN = ('const uint32_t perBlock = p.blockLen / esz;',
           'RadiusAlnRec(1u, (const void *)src.p, (unsigned)p.blockLen, (unsigned)p.blockCount);\n'
           '    const uint32_t perBlock = p.blockLen / esz;')
HOOK_OUT = ('const uint32_t n = p.blockLen / (uint32_t)sizeof(T);',
            'RadiusAlnRec(2u, (const void *)dst.p, (unsigned)p.blockLen, 1u);\n'
            '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);')

_orig_open = V.io.open


def _inject_shim(txt):
    for pat, rep in (HOOK_IN, HOOK_OUT):
        if txt.count(pat) != 1:
            raise SystemExit('[v2169] shim 锚点命中 %d 次（必须 1）：%s' % (txt.count(pat), pat[:60]))
        txt = txt.replace(pat, rep)
    return PREFIX + txt


def _open(path, *a, **kw):
    f = _orig_open(path, *a, **kw)
    try:
        same = os.path.abspath(str(path)) == os.path.abspath(SHIM)
    except Exception:
        same = False
    if not same:
        return f
    txt = f.read()
    f.close()
    return io.StringIO(_inject_shim(txt))


V.io.open = _open

# ---- 按 exe 归属：每次 exe 退出后读 dump 的增量，把「违规签名」绑到具体编译标签上 ----
_orig_run = V.subprocess.run


def _run(cmd, *a, **kw):
    size0 = os.path.getsize(DUMP) if os.path.isfile(DUMP) else 0
    r = _orig_run(cmd, *a, **kw)
    try:
        exe = str(cmd[0])
    except Exception:
        exe = ''
    if exe.lower().endswith('.exe') and os.path.isfile(DUMP) and os.path.getsize(DUMP) > size0:
        with open(DUMP, 'rb') as f:
            f.seek(size0)
            blk = f.read().decode('utf-8', 'replace')
        m = re.search(r'非法访存 (\d+) 次 / 共 (\d+) 次', blk)
        if m:
            s = 'BAD %s / %s' % (m.group(1), m.group(2))
        else:
            m2 = re.search(r'非法访存 0 次（共记录 (\d+) 次', blk)
            s = 'ok  0 / %s' % (m2.group(1) if m2 else '?')
        print('[SITE] %-26s %s' % (os.path.splitext(os.path.basename(exe))[0], s))
    return r


V.subprocess.run = _run

# ---- 按**用例名**归属：main() 逐用例调 run_one(exe, name, n, m, d, k, r, f16, ...) ----
_orig_run_one = V.run_one


def _summ(size0):
    if not os.path.isfile(DUMP) or os.path.getsize(DUMP) <= size0:
        return '-'
    with open(DUMP, 'rb') as f:
        f.seek(size0)
        blk = f.read().decode('utf-8', 'replace')
    m = re.search(r'非法访存 (\d+) 次 / 共 (\d+) 次', blk)
    if m:
        return 'BAD %s/%s' % (m.group(1), m.group(2))
    m2 = re.search(r'非法访存 0 次（共记录 (\d+) 次', blk)
    return 'ok 0/%s' % (m2.group(1) if m2 else '?')


def _run_one(exe, name, n, m_, d, k, r, f16, ign=0, hot=0):
    size0 = os.path.getsize(DUMP) if os.path.isfile(DUMP) else 0
    out = _orig_run_one(exe, name, n, m_, d, k, r, f16, ign, hot)
    print('[CASE] %-16s n=%-6d m=%-7d k=%-3d r=%-6s f16=%d | %s'
          % (name, n, m_, k, r, f16, _summ(size0)))
    return out


V.run_one = _run_one

# 只跑 c6 四档（qa 四类各一）：k=4 ⇒ qa=1；k=8 ⇒ !kW qa=1；k=9/k=15 ⇒ kW qa=4
C6_ONLY = [
    ('c6-k4', 8192, 65536, 4, 0, 'kAln=0 qa=1'),
    ('c6-k8', 8192, 65536, 8, 0, '!kW qa=1'),
    ('c6-k9', 8192, 65536, 9, 0, 'kW rst=16 qa=4'),
    ('c6-k15', 8192, 65536, 15, 0, 'kW rst=16 qa=4'),
]

if __name__ == '__main__':
    _only = os.environ.get('PROBE_ONLY', '').strip()
    if _only:
        _ws = [w.strip() for w in _only.split(',') if w.strip()]
    elif '--all' in sys.argv:
        _ws = []
    else:
        _ws = [s[0] for s in C6_ONLY]
    if _ws:
        _sel = [c for c in V.CASES if any(str(c[0]).startswith(w) for w in _ws)]
        if not _sel:
            raise SystemExit('[v2169] 形状过滤无匹配：%s' % ','.join(_ws))
        print('[v2169] 形状过滤 ⇒ %d 个：%s' % (len(_sel), ' '.join(str(c[0]) for c in _sel[:12])))
        V.CASES = _sel
    V.OUTD = os.path.join(V.ROOT, 'build', 'v2169_aln_out')
    if not os.path.isdir(V.OUTD):
        os.makedirs(V.OUTD)
    print('[v2169] 对齐故障注入已启用（R1 GM 基址 32 B / R2 strided blockLen ≥ 32）')
    V.main()
