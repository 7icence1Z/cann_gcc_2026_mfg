# -*- coding: utf-8 -*-
"""[v2248] `RadiusGlobalCSR` 逐阶段执行面 —— **切点法**（比快照法可靠）。

## 为什么要换掉 `anatomy_c3.py` 的快照法
`build/v2202_suite/run_suite.py` L54/L86/L146 用 **40 条真 `std::thread` + 可重用屏障**
模拟 40 个 AIV（`g_vec_ub` 被替换成 `thread_local`）。而快照探针的
`gPReg[10][16]` / `gPCur[16]` 是**文件级 static，40 线程共享**；`PReg` 的算法是
`delta = now - gPCur; gPCur = now` ⇒ **任何一个线程写基线都会抹掉别人的基线**
⇒ 真实总量被**随机重分配**到 R1..R6（行和仍=总量 ⇒ 总量可信、逐行不可信）。

反证（静态数 vs 行读数，方向相反）：
  · S1 静态 = 424 次（8 段×16 点×2 + 40 行×2 维×2 + 8 写），行 R1 报 2 158（偏大 5×）；
  · S2 静态 ≈ 1 692 次（410 点 ×(1R+1R+1W+1W) + 13 查询），行 R2 只报 86（偏小 20×）。

## 切点法
在每个阶段注释锚点处插 `return true;`（锚点紧跟在上一阶段的 `syncAll()` 之后
⇒ 40 个核**同点**返回，屏障不会挂死）。对每个切点单独编译一次，读
**进程退出时（40 线程 join 之后、单线程）**的全局计数器总量 ⇒ 无快照、无 race。
    CUT k 的总量 − CUT k−1 的总量 = 第 k 阶段自己的执行面（精确，不是摊派）。
代价：被切的用例 golden FAIL（预期，只读计数不看 verdict）。

切点（k=0 入口 / k=1..6 在「阶段 1..6」注释之前 / k=7 不切=全跑）：
    0 入口（进函数到阶段 1 之前：形状门 + UB 布局 + 表）
    1..6 阶段 1..6 之前        7 全程

用法：`python -B build/v2248_cutside/anat_cut.py [包名] [--cases=a,b]`
  默认包 = `v2221-s4pack-c4dma`；临时包 `ops/radius/v2248-cut-tmp`（跑完自删）。
"""
import importlib.util
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, 'ops', 'radius', (sys.argv[1] if len(sys.argv) > 1 else 'v2221-s4pack-c4dma'))
argcases = 'all'
for a in sys.argv[1:]:
    if a.startswith('--cases='):
        argcases = a.split('=')[1]
DST = os.path.join(ROOT, 'ops', 'radius', 'v2248-cut-tmp')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

CN = ['vec', 'bar', 'dc', 'dcc', 'ubR', 'ubW', 'gmR', 'gath',
      'cmp', 'gmsk', 'cvi', 'sf', 'wait', 's32', 'mrg', 'mrgP']
CNAME = dict(zip(CN, [
    '向量指令发射次数', 'PipeBarrier 次数', 'GM->UB 元素数', 'GM->UB 发射次数',
    'UB 标量读 GetValue', 'UB 标量写 SetValue', 'GM 标量读', 'Gather 次数',
    'CompareScalar 次数', 'GatherMask 次数', 'CreateVecIndex 次数',
    'SetFlag 次数', 'WaitFlag 次数', 'Sort32 次数', 'MrgSort 次数', 'MrgSort proposal 数']))

GLOB_T = r'''
// ===== [v2248 CUT] 进程退出时打印 16 个全局计数器总量（40 线程已 join，单线程读，无 race）=====
#include <cstdio>
static long long gV2248Meta[5] = {-1, -1, -1, -1, -1};
static inline void V2248Meta(long long n, long long m, long long kk, long long d, long long h) {
    if (gV2248Meta[0] < 0) {
        gV2248Meta[0] = n; gV2248Meta[1] = m; gV2248Meta[2] = kk;
        gV2248Meta[3] = d; gV2248Meta[4] = h;
    }
}
struct V2248CutDump {
    ~V2248CutDump() {
        FILE *fp = (FILE *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf(fp, "TOT n=%lld m=%lld k=%lld D=%lld f16=%lld |",
                gV2248Meta[0], gV2248Meta[1], gV2248Meta[2], gV2248Meta[3], gV2248Meta[4]);
        fprintf(fp, " %lld", (long long)g_n_vec);
        fprintf(fp, " %lld", (long long)g_n_bar);
        fprintf(fp, " %lld", (long long)g_n_dc);
        fprintf(fp, " %lld", (long long)g_n_dcc);
        fprintf(fp, " %lld", (long long)g_n_get);
        fprintf(fp, " %lld", (long long)g_n_set);
        fprintf(fp, " %lld", (long long)g_n_get_gm);
        fprintf(fp, " %lld", (long long)g_n_gath);
        fprintf(fp, " %lld", (long long)g_n_cmp);
        fprintf(fp, " %lld", (long long)g_n_gmsk);
        fprintf(fp, " %lld", (long long)g_n_cvi);
        fprintf(fp, " %lld", (long long)g_n_sf);
        fprintf(fp, " %lld", (long long)g_n_wait);
        fprintf(fp, " %lld", (long long)g_sort32_calls);
        fprintf(fp, " %lld", (long long)g_mrgsort_calls);
        fprintf(fp, " %lld", (long long)g_mrgsort_pairs);
        fprintf(fp, "\n");
        fclose(fp);
    }
};
static V2248CutDump gV2248CutDump;   // ← 必须有实例，否则析构器永不执行（首版漏了，8 个切点日志全空）
'''

STAGE_ANCHOR = {
    1: '// ================= 阶段 1：',
    2: '// ================= 阶段 2：',
    3: '// ================= 阶段 3：',
    4: '// ================= 阶段 4：',
    5: '// ================= 阶段 5：',
    6: '// ================= 阶段 6：',
}
ENTRY_ANCHOR = '    if (a.bid < 0 || a.bid >= 40) { return false; }'
META_INS = ('\n    V2248Meta((long long)a.n, (long long)a.m, (long long)a.k,'
            ' (long long)DD, (long long)(FP16 ? 1 : 0));\n')
KERNEL_ANCHOR = ('template <int DD, bool FP16, class SyncFn>\n'
                 '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(')


def log_path(k):
    return os.path.join(HERE, '_cut_%d.log' % k)


def build(k):
    """k=0..6：在阶段 1..6 之前 / 入口之后切；k=7：不切（全跑）。"""
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count(KERNEL_ANCHOR) == 1, '内核锚点命中 %d 次' % t.count(KERNEL_ANCHOR)
    glob = GLOB_T.replace('__LOG__', log_path(k).replace('\\', '/'))
    t = t.replace(KERNEL_ANCHOR, glob + '\n' + KERNEL_ANCHOR)
    assert t.count(ENTRY_ANCHOR) == 1, '入口锚点命中 %d 次' % t.count(ENTRY_ANCHOR)
    t = t.replace(ENTRY_ANCHOR, ENTRY_ANCHOR + META_INS)
    if k <= 6:
        if k == 0:
            anchor = ENTRY_ANCHOR + META_INS
            ins = anchor + '    return true;   // [v2248 CUT] 入口切\n'
        else:
            anchor = STAGE_ANCHOR[k]
            ins = ('    return true;   // [v2248 CUT] 阶段 %d 之前切\n    ' % k) + anchor
        assert t.count(anchor) == 1, '切点锚点 k=%d 命中 %d 次' % (k, t.count(anchor))
        t = t.replace(anchor, ins)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    if os.path.exists(log_path(k)):
        os.remove(log_path(k))


ALL_CASES = [
    # name, n, m, d, k, r, dtype, ign, same, hf, bx, by, bns
    ('cut-c3-m512-r6',   16385,   512, 2, 64,  6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('cut-c4-m1250-r6',  24576,  1250, 2, 64,  6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('cut-c5-m5k-r6',    57344,  5000, 2, 64,  6.0, 'f16', 0, False, 400, 1, 1, (40,)),
]
CASES = ALL_CASES if argcases == 'all' else [c for c in ALL_CASES if c[0] in argcases.split(',')]


def read_tot(k):
    """{casekey: [16 ints]}；casekey = (n,m,k,D,f16)"""
    p = log_path(k)
    out = {}
    if not os.path.exists(p):
        return out
    for ln in io.open(p, encoding='utf-8'):
        f = ln.split()
        if not f or f[0] != 'TOT' or '|' not in f:
            continue
        bar = f.index('|')
        meta = {}
        for kv in f[1:bar]:
            a, b = kv.split('=')
            meta[a] = int(b)
        key = (meta.get('n'), meta.get('m'), meta.get('k'), meta.get('D'), meta.get('f16'))
        out[key] = [int(x) for x in f[bar + 1:bar + 17]]
    return out


def main():
    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = CASES
    for k in range(8):
        build(k)
        print('\n===== [v2248 CUT] 编译/跑切点 k=%d (%d 用例) =====' % (k, len(CASES)))
        try:
            mod.main(['run_suite.py', os.path.basename(DST)])
        except SystemExit:
            pass
        if os.path.isdir(DST):
            shutil.rmtree(DST, ignore_errors=True)

    rows = {k: read_tot(k) for k in range(8)}
    print('\n\n########## 切点日志体检 ##########')
    for k in range(8):
        print('  k=%d  %s  记录 %d 条' % (k, 'OK  ' if os.path.exists(log_path(k)) else '缺失',
                                          len(rows[k])))
    keys = sorted(set().union(*[set(r.keys()) for r in rows.values()]))
    names = ['entry', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'tail']
    hdr = 'stage'.ljust(8) + ''.join(c.rjust(9) for c in CN)
    for key in keys:
        n, m, kk, d, f16 = key
        print('\n\n########## [v2248 CUT] n=%s m=%s k=%s D=%s f16=%s 逐阶段执行面'
              '（切点差分，**40 核合计**；÷40 = 每核）##########' % (n, m, kk, d, f16))
        print(hdr)
        prev = None
        for k in range(8):
            cur = rows[k].get(key)
            if cur is None:
                continue
            if prev is None:
                dd = cur                      # entry 段：函数入口前无历史
                nm = names[0]
            else:
                dd = [cur[i] - prev[i] for i in range(16)]
                nm = names[k]
            print(nm.ljust(8) + ''.join(str(x).rjust(9) for x in dd))
            prev = cur
        if prev is None:
            continue
        print('-' * (8 + 9 * 16))
        print('TOTAL   ' + ''.join(str(x).rjust(9) for x in prev))
        print('PERCORE ' + ''.join(('%.1f' % (x / 40.0)).rjust(9) for x in prev))
        ub = prev[4] + prev[5]
        print('★ ubR+ubW = %d 次/40核 = %.1f 次/核 ⇒ ×7.4 = %.0f cycle/核 = %.2f us/核'
              % (ub, ub / 40.0, ub / 40.0 * 7.4, ub / 40.0 * 7.4 * 0.5556 / 1000.0))
        # 逐阶段的 ubR+ubW（每核 + cycle + us）
        print('\n逐阶段 ubR+ubW（每核 / cycle / us）:')
        prev = None
        for k in range(8):
            cur = rows[k].get(key)
            if cur is None:
                continue
            if prev is None:
                dd = cur
                nm = names[0]
            else:
                dd = [cur[i] - prev[i] for i in range(16)]
                nm = names[k]
            s = (dd[4] + dd[5]) / 40.0
            print('  %-6s %8.1f  %8.0f  %7.2f' % (nm, s, s * 7.4, s * 7.4 * 0.5556 / 1000.0))
            prev = cur
    return 0


if __name__ == '__main__':
    sys.exit(main() or 0)
