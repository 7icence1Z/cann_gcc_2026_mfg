# -*- coding: utf-8 -*-
"""[v330] 静态指令计数 + 时间分解（c1 / c7 真实形状）。

交付三样：
  ① **时间分解**（动态、同一编译器/同一二进制族、逐项消融）：固定项 / 每点扫描 / 空槽填充；
  ② **指令计数**（机器口径）：`objdump -d` 逐函数取循环体指令数 × 实测工作量
     ⇒ 每核已执行指令数、每个候选删掉多少条；
  ③ 两个开关在同一形状上的 A/B 加速比（min-of-7）。

为什么要两种：①是 x86 实测（ccec 的 codegen 不同），②是静态数；两者同量级结论才站得住。

两个**必须**说明的代理偏差（预登记全靠它，不写清楚就是骗自己）：
  * GCC12 在 `-O2` 就自动向量化 ⇒ 不关掉的话 x86 会把扫描压成 SIMD，
    每点单价远低于 AIV 标量 ⇒ 本文构建一律 `-fno-tree-vectorize -fno-tree-slp-vectorize`；
  * c1 的**真实命中率**未知，但已知"填 291 槽 / 空 2109 槽"（第 118–124 炮的槽级读数）
    ⇒ 每查询 ~3.9 个命中 ⇒ 扫满 `n` 且几乎不提前退出。生成数据用 `r` 二分标定到这个命中率，
    否则 `r=1.0` 会让 k=32 在 ~400 点就填满，工作量差 11 倍（实测过：n=447 与 n=4474 只差 2× 时间）。

用法: python -B build/research/launch/count.py
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ab  # noqa: E402

OUTD = ab.OUTD
BN = 40
N, M, D, K = 4474, 75, 3, 32
TARGET_HITS = 3.88          # 291 槽 / 75 查询
GX = ['-O2', '-fno-tree-vectorize', '-fno-tree-slp-vectorize', '-std=c++17', '-w']

# 消融补丁（只作用于研究副本，不发货）：把"填充"或"扫描"整段摘掉
P_NOFILL = [('    if (len <= 0) {\n        return;\n    }',
             '    if (len <= 0 || rad_skip) {\n        (void)o0; (void)o1;\n        return;\n    }')]
P_NOOP = P_NOFILL + [('    if (r > 0.0f || r2 > 0.0f) {\n        int64_t j = 0;',
                      '    if (false) {\n        int64_t j = 0;')]

BUILDS = [
    ('full',   {}, []),
    ('nofill', {}, P_NOFILL),
    ('noop',   {}, P_NOOP),
    ('v330',   {}, []),
    ('v325',   {'FILLTAIL': 0, 'PLAIN': 0}, []),
    ('fill0',  {'PLAIN': 0}, []),
    ('plain0', {'FILLTAIL': 0}, []),
]


def build(name, switches, patches):
    core = ab.variant_core(switches, instrument=False)
    if patches:
        core = core.replace('__aicore__ inline void RadiusFillEmpty(',
                            'static const bool rad_skip = true;\n__aicore__ inline void RadiusFillEmpty(', 1)
        for a, b in patches:
            if a not in core:
                raise SystemExit('消融锚点失配 %s: %r' % (name, a[:40]))
            core = core.replace(a, b)
    src = (ab.PRELUDE + ab.HELPERS
           + 'namespace v_old {\n' + ab.core_of(ab.OLD_KERNEL) + '\n}\n'
           + 'namespace v_new {\n' + core + '\n}\n' + ab.DRIVER)
    sp = os.path.join(OUTD, 'ct_%s.cpp' % name)
    exe = os.path.join(OUTD, 'ct_%s.exe' % name)
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run(['g++'] + GX + ['-o', exe, sp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 %s:\n%s' % (name, (p.stderr or '')[:3000]))
    return exe


def make_case(path, r, fp16):
    rng = __import__('random').Random(4242)
    c = ab.mk(rng, N, M, D, K, 0, fp16, r, 'single')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('1\n' + ' '.join(ab.case_tokens(c)) + '\n')


def time_one(exe, cas):
    p = subprocess.run([exe, cas, 'time'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    best = None
    for m in re.finditer(r'TIME case=\d+ bn=(\d+) off=(\d+) us=([\d.]+) hits=(\d+)', out):
        if int(m.group(1)) == BN and int(m.group(2)) == 0:
            v = (float(m.group(3)), int(m.group(4)))
            best = v if best is None else (min(best[0], v[0]), v[1])
    if best is None:
        raise SystemExit('计时无输出:\n' + out[:1500])
    return best


def calibrate(exe, fp16):
    lo, hi = 0.01, 1.0
    for _ in range(14):
        mid = 0.5 * (lo + hi)
        make_case(os.path.join(OUTD, '_cal.txt'), mid, fp16)
        _, hits = time_one(exe, os.path.join(OUTD, '_cal.txt'))
        per = hits / float(M)
        if per < TARGET_HITS:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi), per


FORCE = r'''
namespace v_new {
void __force_inst(void) {
    __gm__ int64_t *o = (__gm__ int64_t *)0;
    __gm__ uint8_t *x = (__gm__ uint8_t *)0;
    RadiusScanQueryPlain<3, false>(0, x, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1, false,
                                   o, o, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL, 1);
    RadiusScanQueryPlain<3, true>(0, x, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1, false,
                                  o, o, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL, 1);
    RadiusScanQuery<3, false>(0, 0, 1, 0, x, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1, false,
                              o, o, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL, false, 0, 1, false);
    RadiusScanQuery<3, true>(0, 0, 1, 0, x, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1, false,
                             o, o, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL, false, 0, 1, false);
    RadiusFillEmpty(o, o, 0, 1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}
}  // namespace v_new
'''


def static_obj(tag, switches, noput=False):
    """编成 .o：只把 4 个热点函数标 noinline，其余（Dist2/Put）照常内联
    ⇒ 循环体是**真实**的已内联形态，又能按符号边界逐函数数。
    noput=True：把 RadiusPut 换成空操作 ⇒ 循环体只剩"点测试 + 比较"，
    用它把"每点单价"从"命中写路径"里剥出来（c1 每查询只有 3.9 个命中，写路径极冷）。"""
    core = ab.variant_core(switches, instrument=False)
    if noput:
        a = '    if (s >= a0 && s < b0) { o0[s] = vi; }'
        if a not in core:
            raise SystemExit('noput 锚点失配')
        core = core.replace('__aicore__ inline void RadiusPut(',
                            'static volatile long long rad_sink = 0;\n'
                            '__aicore__ inline void RadiusPut(', 1)
        # 保留 vi/vj 的**数据依赖**（否则整段扫描被死代码消除、符号直接消失），
        # 但去掉 2 次 GM 写 ⇒ 只剩"点测试 + 比较 + 计数"。
        core = core.replace('    if (s >= a0 && s < b0) { o0[s] = vi; }\n'
                            '    if (s >= a1 && s < b1) { o1[s] = vj; }',
                            '    (void)o0; (void)o1; (void)a0; (void)b0; (void)a1; (void)b1;\n'
                            '    if ((s & 1) == 0) { rad_sink += vi; } else { rad_sink += vj; }', 1)
    NOI = '__aicore__ __attribute__((noinline)) void '
    for a in ('__aicore__ inline void RadiusScanQuery(int64_t i',
              '__aicore__ inline void RadiusScanQueryPlain(int64_t i',
              '__aicore__ inline void RadiusFillEmpty(',
              '__aicore__ inline void RadiusRunPlain('):
        b = a.replace('__aicore__ inline void ', NOI)
        if a not in core:
            raise SystemExit('noinline 锚点失配: %r' % a[:40])
        core = core.replace(a, b, 1)
    src = (ab.PRELUDE + ab.HELPERS + 'namespace v_new {\n' + core + '\n}\n' + FORCE)
    sp = os.path.join(OUTD, 'st_%s.cpp' % tag)
    ob = os.path.join(OUTD, 'st_%s.o' % tag)
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run(['g++', '-O2', '-fno-tree-vectorize', '-fno-tree-slp-vectorize',
                        '-std=c++17', '-w', '-c', '-o', ob, sp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('静态编译失败 %s:\n%s' % (tag, (p.stderr or '')[:3000]))
    return ob


def disasm(ob):
    out = subprocess.run(['objdump', '-d', '--no-show-raw-insn', ob],
                         capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    funcs, cur = {}, None
    for line in out.splitlines():
        m = re.match(r'^[0-9a-fA-F]+ <(.+)>:$', line)
        if m:
            cur = m.group(1)
            funcs[cur] = []
            continue
        m = re.match(r'^\s+([0-9a-fA-F]+):\s+(\S+)\s*(.*)$', line)
        if m and cur is not None:
            funcs[cur].append((int(m.group(1), 16), m.group(2), m.group(3).strip()))
    return funcs


def loops_of(insns):
    """返回"叶子循环"体的指令数列表。

    只有"体内不含别的向后跳转"的循环才是热循环体：v325 的 `RadiusScanQuery` 里
    pass 外层的向后跳转**横跨**整个 j 循环，按跨度取最大会把外层循环当成热体（虚高 2 倍）。
    叶子化之后，4 点展开的 j 循环体和空槽收尾循环体都被正确分开。
    """
    addr2i = {a: i for i, (a, _, _) in enumerate(insns)}
    spans = []
    for i, (a, mn, op) in enumerate(insns):
        if not mn.startswith('j'):
            continue
        m = re.match(r'^([0-9a-fA-F]+)\b', op)
        if not m:
            continue
        tgt = int(m.group(1), 16)
        if tgt <= a and tgt in addr2i:
            spans.append((addr2i[tgt], i))
    leaf = []
    for (t0, i0) in spans:
        nested = any((t0 <= t1 and i1 <= i0 and (t1, i1) != (t0, i0)) for (t1, i1) in spans)
        if not nested:
            leaf.append(i0 - t0 + 1)
    return leaf


def pick(funcs, prefix):
    cand = [k for k in funcs if k.startswith(prefix)]
    if not cand:
        raise SystemExit('objdump 里找不到符号 %s（有: %s）'
                         % (prefix, [k for k in funcs][:12]))
    return cand[0]


MANG = [
    ('plain_f32', '_ZN5v_new20RadiusScanQueryPlainILi3ELb0EE'),
    ('plain_f16', '_ZN5v_new20RadiusScanQueryPlainILi3ELb1EE'),
    ('old_f32',   '_ZN5v_new15RadiusScanQueryILi3ELb0EEE'),
    ('old_f16',   '_ZN5v_new15RadiusScanQueryILi3ELb1EEE'),
    ('fill',      '_ZN5v_new15RadiusFillEmpty'),
    ('runp',      '_ZN5v_new14RadiusRunPlain'),
]


def instr_part(say):
    say('')
    say('== ③ 静态指令计数（objdump -d；只有 4 个热点函数 noinline，Dist2/Put 照常内联）==')
    obs = {'off': static_obj('off', {'FILLTAIL': 0, 'PLAIN': 0}),
           'on': static_obj('on', {}),
           'off_np': static_obj('off_np', {'FILLTAIL': 0, 'PLAIN': 0}, noput=True),
           'on_np': static_obj('on_np', {}, noput=True)}
    info = {}
    for tag, ob in obs.items():
        fs = disasm(ob)
        row = {}
        for key, pre in MANG:
            cand = [k for k in fs if k.startswith(pre)]
            if not cand:
                continue
            ins = fs[cand[0]]
            body = loops_of(ins)
            row[key] = (len(ins), sorted(body, reverse=True), sum(body))
        info[tag] = row
    for tag in ('off', 'on'):
        for key, (n, body, s) in info[tag].items():
            say('  %-3s %-9s 函数 %4d 条 | 循环体 %s | 循环体合计 %d'
                % (tag, key, n, body[:5], s))
    with open(os.path.join(OUTD, 'instr_raw.log'), 'w', encoding='utf-8', newline='\n') as f:
        for tag in obs:
            f.write('### %s\n' % tag)
            for key, (n, body, s) in info[tag].items():
                f.write('%-9s %4d  %s  sum=%d\n' % (key, n, body, s))
    return info


def work_model(say, info):
    """把"循环体指令数 × 实测量"折成每核已执行指令数（c1 标定形状）。

    三个工量全部有实测出处：
      每核查询数 = 75/40；每核点 = 查询 × n；每核空槽 = (2400-291)/40；每核命中 = 291/40。
    每点单价用 noput 构建剥出来（只算"点测试 + 比较"，不含冷路径的命中写）。
    """
    Q = 75.0 / BN
    P = Q * N
    EMPTY = (M * K - 291) / float(BN)
    HIT = 291 / float(BN)
    say('')
    say('== ④ 每核已执行指令模型（c1 标定形状：%.2f 查询 / %.0f 点 / %.1f 空槽 / %.1f 命中）=='
        % (Q, P, EMPTY, HIT))

    def big(tag, key):
        e = info.get(tag, {}).get(key)
        return (e[1][0] if e and e[1] else 0), (e[2] if e else 0)

    out = []
    for dt, oldk, newk in (('fp32', 'old_f32', 'plain_f32'), ('fp16', 'old_f16', 'plain_f16')):
        # 扫描指令流两边**同源同文本**（4 点展开 + RadiusPut）⇒ 每点单价必须取同一个数，
        # 否则"Δ扫描"是拿两个不同构建的不同循环体相减，会凭空生出 3% 的假收益。
        ip, _ = big('on_np', newk)
        ip = ip / 4.0
        bw_o, _ = big('off', oldk)
        bw_n, _ = big('on', newk)
        ihit = max(bw_n / 4.0 - ip, 0.0)
        body_old = info['off'][oldk][1]
        is_old = body_old[-1] if len(body_old) > 1 else 0
        is_new = (max(info['on']['fill'][1]) / 4.0) if info['on'].get('fill') and info['on']['fill'][1] else 0
        scan = P * ip + HIT * ihit
        fill_o, fill_n = EMPTY * is_old, EMPTY * is_new
        proq = 25.0          # PLAIN 每查询删掉的批相关前导（按反汇编逐条估：二分 4 + 批前进 3 + xb/xe/xbe 4 + v313 4 + 第二段 pass 4 + yb 2 ≈ 21–30）
        plain_d = Q * proq
        tot_o = scan + fill_o + plain_d
        tot_n = scan + fill_n
        say('  %s: 每点 %.1f 条 | 每命中写 %.1f 条 | 空槽收尾 %.1f -> %.1f 条'
            % (dt, ip, ihit, is_old, is_new))
        say('  %s: 每核 = 扫描 %.0f + 空槽 %.0f + 每查询前导 %.0f => %.0f 条(旧) -> %.0f 条(新)'
            % (dt, scan, fill_o, plain_d, tot_o, tot_n))
        say('  %s: FILLTAIL 删 %.0f 条 (%.3f%%) | PLAIN 删 %.0f 条 (%.3f%%) | 合计 %.0f 条 = **%.3f%%** => 指令口径 1.0%.3fx'
            % (dt, fill_o - fill_n, 100.0 * (fill_o - fill_n) / tot_o, plain_d, 100.0 * plain_d / tot_o,
               tot_o - tot_n, 100.0 * (tot_o - tot_n) / tot_o, round(1000.0 * tot_n / tot_o) / 1000.0))
        out.append(dict(dt=dt, ip=ip, ihit=ihit, is_old=is_old, is_new=is_new,
                        scan=scan, fill_o=fill_o, fill_n=fill_n, plain_d=plain_d,
                        tot_o=tot_o, tot_n=tot_n))
    return out



def main():
    os.makedirs(OUTD, exist_ok=True)
    exe = {}
    for nm, sw, pt in BUILDS:
        print('编译 %s ...' % nm, flush=True)
        exe[nm] = build(nm, sw, pt)

    lines = []
    def say(s):
        enc = sys.stdout.encoding or 'utf-8'
        sys.stdout.write((s + '\n').encode(enc, 'replace').decode(enc))
        lines.append(s)

    say('== ① 命中率标定（c1 已知：填 291 槽 / 空 2109 槽 / 75 查询）==')
    res = {}
    for tag, fp16 in (('c1 fp32 d3', False), ('c7 fp16 d3', True)):
        r, per = calibrate(exe['full'], fp16)
        res[tag] = (r, fp16)
        say('  %-12s r=%.5f -> 每查询命中 %.2f（目标 %.2f）' % (tag, r, per, TARGET_HITS))

    say('')
    say('== ② 时间分解（bn=40，min-of-7，x86 标量代理）==')
    for tag, (r, fp16) in res.items():
        cas = os.path.join(OUTD, '_c_%s.txt' % tag.split()[0])
        make_case(cas, r, fp16)
        t = {}
        for nm in ('full', 'nofill', 'noop', 'v325', 'v330', 'fill0', 'plain0'):
            t[nm], hits = time_one(exe[nm], cas)
        fixed = t['noop']
        scan = t['nofill'] - t['noop']
        fill = t['full'] - t['nofill']
        say('  %-12s 全量 %8.2fus | 固定项 %7.2f (%5.2f%%) | 每点扫描 %8.2f (%6.2f%%) | 空槽填充 %7.2f (%5.2f%%)'
            % (tag, t['full'], fixed, 100 * fixed / t['full'], scan, 100 * scan / t['full'],
               fill, 100 * fill / t['full']))
        say('  %-12s 逐开关: 全关 %8.2f | 只开FILLTAIL %8.2f | 只开PLAIN %8.2f | 两个都开 %8.2f'
            % ('', t['v325'], t['fill0'], t['plain0'], t['v330']))
        say('  %-12s 加速比: FILLTAIL %5.3fx | PLAIN %5.3fx | 合计 %5.3fx （hits=%d）'
            % ('', t['v325'] / t['fill0'], t['v325'] / t['plain0'], t['v325'] / t['v330'], hits))

    info = instr_part(say)
    work_model(say, info)
    with open(os.path.join(OUTD, 'count_time.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return 0



if __name__ == '__main__':
    sys.exit(main())
