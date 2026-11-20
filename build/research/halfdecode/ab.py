# -*- coding: utf-8 -*-
"""[v327-halfdecode] 新旧 CORE 的 A/B 逐字节对拍（本地 hostsim 驱动）。

口径：同一份输入、同一套驱动，只换 extract_core() 取出来的 CORE 源码
      (v325-multiplex vs v327-halfdecode)，输出 int64 逐字节相同才算通过。

两段：
  A 段 = tools/radius_hostsim.py 内置 519 条用例（原样驱动），
        4 个 bn 分核 × 2 种 G_SEG（0/1）× qblk ∈ {0,8}
        ⇒ 覆盖单查询扫描 / 分块倒置扫描 / seg 批窗 / fp16 x&y 解码 全部路径。
  B 段 = 自造 fp16 边界用例（IO 模式，bin 布局完全可控）：
        次正规 x/y、±0、0x7BFF/0x7C00/0x7E00（inf/nan payload）、
        r ∈ {0, 1e-24, 1e-9, 1, 1e30}、d ∈ {2,3}、k ∈ {1,4,32,64}(>N 也有)、
        single / multi(bx=by=3) / ymulti(bx=1,by=3)，qblk ∈ {0,1,2,4,8}
        （production qblk 表：0/8/4/2/8/8/0/0，1 用于归一化覆盖）。
        另有 fp32 对照用例 ⇒ 同时证明 fp32 格一字不动。

判据：逐文件 bytes 相等；任一不等即 FAIL 并列首个差异的 (case, bn, qblk, 偏移)。

用法：python -B build/research/halfdecode/ab.py [--skip-a] [--skip-b]
产物：build/research/halfdecode/work/{A,B}_{base,new}/*.bin、ab.log
"""
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
BASE_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
NEW_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v327-halfdecode', 'op_kernel', 'radius.cpp')
WORK = os.path.join(HERE, 'work')
LOG = os.path.join(HERE, 'ab.log')

GXX = ['g++', '-O1', '-std=c++17', '-w']

LINES = []


def log(s=''):
    LINES.append(s)
    print(s.encode('ascii', 'backslashreplace').decode())


def load_sim():
    spec = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def compile_to(src_path, exe_path, extra=()):
    cmd = GXX + list(extra) + ['-o', exe_path, src_path]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 %s\n%s' % (src_path, (p.stderr or '')[:6000]))


# ---------------------------------------------------------------- A 段：519 内置
def build_sim(m, core, seg_on, tag):
    drv = (m.DRIVER.replace('__G_SEG__', '1' if seg_on else '0')
                    .replace('__G_POLICY__', '0')
                    .replace('__G_CAPR__', '456')
                    .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);' if seg_on else ';')
                    .replace('__QBLK_ASSIGN__', 'a.qblk = g_qblk;'))
    anchor = 'static void check(const CaseIn& c, const char* tag) {'
    assert anchor in drv, 'check() 锚点丢了'
    inject = (
        'static const char* g_dumpdir = ".";\n'
        'static void dump_bin(int64_t id, const std::vector<int64_t>& v) {\n'
        '    char path[512];\n'
        '    snprintf(path, sizeof(path), "%s/c%07lld.bin", g_dumpdir, (long long)id);\n'
        '    FILE* f = fopen(path, "wb");\n'
        '    if (!f) { printf("dump open fail\\n"); return; }\n'
        '    if (!v.empty()) fwrite(v.data(), sizeof(int64_t), v.size(), f);\n'
        '    fclose(f);\n'
        '}\n')
    drv = drv.replace(anchor, inject + anchor, 1)
    block = ('        if (c.D == 3) {\n'
             '            if (c.fp16) run_kernel<3, true>(c, got, bn);\n'
             '            else        run_kernel<3, false>(c, got, bn);\n'
             '        } else {\n'
             '            if (c.fp16) run_kernel<2, true>(c, got, bn);\n'
             '            else        run_kernel<2, false>(c, got, bn);\n'
             '        }\n')
    assert block in drv, 'run_kernel 块锚点丢了'
    drv = drv.replace(block, block + '        dump_bin((int64_t)g_cases * 100 + bn, got);\n', 1)
    assert 'int main() {' in drv, 'main 锚点丢了'
    drv = drv.replace('int main() {',
                      'int main(int argc, char** argv) {\n'
                      '    if (argc > 1) { g_dumpdir = argv[1]; }\n'
                      '    if (argc > 2) { g_qblk = atoll(argv[2]); }', 1)
    src = (m.PRELUDE + m.HELPER + m.HALF_REF + 'static long long g_qblk = 0;\n' + core + drv)
    sp = os.path.join(WORK, 'sim_%s.cpp' % tag)
    exe = os.path.join(WORK, 'sim_%s.exe' % tag)
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    compile_to(sp, exe)
    return exe


def run_sim(exe, dumpdir, qblk):
    if os.path.isdir(dumpdir):
        shutil.rmtree(dumpdir)
    os.makedirs(dumpdir)
    p = subprocess.run([exe, dumpdir, str(qblk)], capture_output=True)
    return p.returncode


def compare_dirs(da, db, label):
    fa = sorted(os.listdir(da))
    fb = sorted(os.listdir(db))
    if fa != fb:
        log('  [%s] 文件集合不同: %d vs %d，缺 %s / 多 %s'
            % (label, len(fa), len(fb), sorted(set(fa) - set(fb))[:3], sorted(set(fb) - set(fa))[:3]))
        return len(fa), 1, '文件集合不同'
    bad = 0
    first = None
    for fn in fa:
        a = open(os.path.join(da, fn), 'rb').read()
        b = open(os.path.join(db, fn), 'rb').read()
        if a != b:
            bad += 1
            if first is None:
                off = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
                first = '%s 长度 %d/%d 首差字节 %d' % (fn, len(a), len(b), off)
    return len(fa), bad, first


def phase_a(m):
    log('=== A 段：hostsim 内置用例（519 条驱动）===')
    cores = {'base': m.extract_core(BASE_KERNEL), 'new': m.extract_core(NEW_KERNEL)}
    md5 = hashlib.md5(cores['base'].encode()).hexdigest(), \
          hashlib.md5(cores['new'].encode()).hexdigest()
    log('CORE md5: base=%s new=%s' % md5)
    total = bad_total = 0
    for seg_on in (0, 1):
        exes = {k: build_sim(m, c, seg_on, '%s_seg%d' % (k, seg_on)) for k, c in cores.items()}
        for qblk in (0, 8):
            da = os.path.join(WORK, 'A_base_seg%d_q%d' % (seg_on, qblk))
            db = os.path.join(WORK, 'A_new_seg%d_q%d' % (seg_on, qblk))
            rc_a = run_sim(exes['base'], da, qblk)
            rc_b = run_sim(exes['new'], db, qblk)
            n, bad, first = compare_dirs(da, db, 'seg%d/q%d' % (seg_on, qblk))
            total += n
            bad_total += bad
            log('  seg=%d qblk=%d: 比对 %d 个输出文件，失败 %d（base rc=%d new rc=%d）%s'
                % (seg_on, qblk, n, bad, rc_a, rc_b, '' if not first else ' 首个差异: ' + first))
            if bad:
                log('  !! 差异内容在 %s / %s' % (da, db))
    log('A 段小结：%d 组，失败 %d' % (total, bad_total))
    return total, bad_total


# ---------------------------------------------------------------- B 段：自造 fp16 边界
SPECIAL16 = [0x0000, 0x8000, 0x0001, 0x8001, 0x0200, 0x83FF, 0x03FF, 0x0400,
             0x3C00, 0xBC00, 0x7BFF, 0x7C00, 0xFE00, 0x7E00, 0x7FFF, 0x3E00]


def make16(rng, count, kind):
    if kind == 'normal':
        arr = rng.uniform(-2.0, 2.0, count).astype(np.float16).view(np.uint16).copy()
    elif kind == 'sub':
        mag = rng.integers(1, 0x400, count).astype(np.uint16)
        sign = (rng.integers(0, 2, count).astype(np.uint16) << 15)
        arr = (mag | sign).astype(np.uint16)
    else:  # mix
        arr = rng.uniform(-2.0, 2.0, count).astype(np.float16).view(np.uint16).copy()
        quarter = max(1, count // 4)
        mag = rng.integers(1, 0x400, quarter).astype(np.uint16)
        sign = (rng.integers(0, 2, quarter).astype(np.uint16) << 15)
        arr[:quarter] = mag | sign
    nsp = min(count, len(SPECIAL16))
    arr[:nsp] = np.array(SPECIAL16[:nsp], dtype=np.uint16)
    return arr.astype(np.uint16)


def make32(rng, count):
    return rng.uniform(-2.0, 2.0, count).astype(np.float32).tobytes()


def split_batches(rng, m, b, min_len=1):
    """把 [0,m) 切成 b 段，可能含空段（b-1 个内部端点，随机且允许重复）。"""
    cuts = [0]
    for _ in range(b - 1):
        cuts.append(int(rng.integers(0, m + 1)))
    cuts.append(m)
    cuts = sorted(cuts)
    return cuts


def make_cases(seed=20261120):
    rng = np.random.default_rng(seed)
    cases = []

    def add(n, m2, d, k, ign, fp16, r, batch, kind):
        if batch == 'single':
            b = 1
        elif batch == 'multi':
            b = 3
        else:
            b = 3
        if batch == 'multi':
            px = split_batches(rng, n, b)
            py = split_batches(rng, m2, b)
        elif batch == 'ymulti':
            px = [0, n]
            py = split_batches(rng, m2, b)
        else:
            px = [0, n]
            py = [0, m2]
        if fp16:
            xb = make16(rng, n * d, kind).tobytes()
            yb = make16(rng, m2 * d, kind).tobytes()
        else:
            xb = make32(rng, n * d)
            yb = make32(rng, m2 * d)
        cases.append(dict(n=n, m=m2, d=d, k=k, ign=ign, fp16=1 if fp16 else 0, r=r,
                          px=px, py=py, xb=xb, yb=yb,
                          name='%s_d%d_k%d_%s_%s%s' % (batch, d, k, kind, 'f16' if fp16 else 'f32',
                                                      '_r%g' % r if r != 1.0 else '')))

    for d in (2, 3):
        for k in (1, 4, 32, 64):
            for batch in ('single', 'multi', 'ymulti'):
                add(64 if batch != 'multi' else 96, 37 if batch == 'single' else 24,
                    d, k, 1 if k % 2 else 0, True, 1.0, batch,
                    'sub' if k in (1, 4) else 'mix')
    for d in (2, 3):
        for r in (0.0, 1e-24, 1e-9, 1e30):
            add(30, 12, d, 32, 0, True, r, 'single', 'sub')
            add(48, 16, d, 32, 1, True, r, 'ymulti', 'mix')
    add(7, 5, 2, 64, 0, True, 1e30, 'single', 'mix')       # K > N
    add(5, 3, 3, 32, 1, True, 1e-24, 'single', 'sub')      # 全次正规
    add(1, 1, 2, 1, 0, True, 1e30, 'single', 'mix')        # 1×1
    for d in (2, 3):
        for k in (4, 64):
            add(64, 24, d, k, 0, False, 1.0, 'single', 'normal')
            add(96, 20, d, k, 1, False, 1.0, 'multi', 'normal')
        add(40, 12, d, 32, 0, False, 1e30, 'single', 'normal')
        add(40, 12, d, 32, 1, False, 0.0, 'ymulti', 'normal')
    return cases


def write_io_case(path, c):
    toks = ['%d' % c['n'], '%d' % c['m'], '%d' % c['d'], '%d' % c['k'], '%d' % c['ign'],
            'f16' if c['fp16'] else 'f32',
            repr(float(c['r'])), '%d' % (len(c['px']) - 1), '%d' % (len(c['py']) - 1)]
    toks += ['%d' % v for v in c['px']]
    toks += ['%d' % v for v in c['py']]
    toks.append(''.join('%02x' % b for b in c['xb']))   # X_HEX 必须是单个 token
    toks.append(''.join('%02x' % b for b in c['yb']))   # Y_HEX
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.write(' '.join(toks) + '\n')


def build_io(m, core, tag):
    drv = (m.DRIVER.replace('__G_SEG__', '1').replace('__G_POLICY__', '0')
                    .replace('__G_CAPR__', '456')
                    .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);')
                    .replace('__QBLK_ASSIGN__', 'a.qblk = g_qblk;'))
    # host 的 seg 口径是 (bx>1) || (by>1)：连 #ifdef RADIUS_IOMODE 块里那行一起换
    assert 'a.seg = (a.bx > 1);' in drv
    drv = drv.replace('a.seg = (a.bx > 1);', 'a.seg = (a.bx > 1) || (a.by > 1);')
    cut = drv.index('int main(')
    iom = m.IO_MAIN
    key = 'int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;'
    assert key in iom, 'IO_MAIN bn 锚点丢了'
    iom = iom.replace(key, key + '\n    g_qblk = (argc > 4) ? atoll(argv[4]) : 0;', 1)
    src = (m.PRELUDE + m.HELPER + m.HALF_REF + 'static long long g_qblk = 0;\n'
           + core + drv[:cut] + iom)
    sp = os.path.join(WORK, 'io_%s.cpp' % tag)
    exe = os.path.join(WORK, 'io_%s.exe' % tag)
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    compile_to(sp, exe, ['-DRADIUS_IOMODE'])
    return exe


def phase_b(m):
    log('')
    log('=== B 段：自造 fp16 边界用例（IO 模式，输出 int64 逐字节）===')
    cores = {'base': m.extract_core(BASE_KERNEL), 'new': m.extract_core(NEW_KERNEL)}
    exes = {k: build_io(m, c, k) for k, c in cores.items()}
    cases = make_cases()
    casefile = os.path.join(WORK, 'cases')
    if os.path.isdir(casefile):
        shutil.rmtree(casefile)
    os.makedirs(casefile)
    for i, c in enumerate(cases):
        write_io_case(os.path.join(casefile, 'case%03d.txt' % i), c)

    total = bad_total = 0
    nsub = sum(1 for c in cases if c['fp16'])
    log('用例 %d 条（fp16 %d / fp32 %d）' % (len(cases), nsub, len(cases) - nsub))
    for i, c in enumerate(cases):
        bn_list = [1, 2] if c['m'] >= 2 else [1]
        for bn in bn_list:
            for qblk in (0, 1, 2, 4, 8):
                outs = {}
                rcs = {}
                for k, exe in exes.items():
                    op = os.path.join(WORK, 'B_%s_case%03d_bn%d_q%d.txt' % (k, i, bn, qblk))
                    p = subprocess.run([exe, os.path.join(casefile, 'case%03d.txt' % i), op,
                                        str(bn), str(qblk)], capture_output=True)
                    rcs[k] = p.returncode
                    if p.returncode != 0:
                        log('  !! %s 运行失败 rc=%d case%03d bn=%d q=%d\n%s'
                            % (k, p.returncode, i, bn, qblk,
                               p.stderr.decode('utf-8', 'replace')[-800:]))
                    outs[k] = open(op, 'rb').read() if os.path.exists(op) else None
                total += 1
                failed = (outs['base'] is None or outs['new'] is None
                          or outs['base'] != outs['new'])
                if failed:
                    bad_total += 1
                    if bad_total <= 3:
                        a, b = outs['base'] or b'', outs['new'] or b''
                        off = next((t for t in range(min(len(a), len(b))) if a[t] != b[t]),
                                   min(len(a), len(b)))
                        log('  差异 %s case%03d bn=%d q=%d 长度 %d/%d 首差 %d rc=%s'
                            % (c['name'], i, bn, qblk, len(a), len(b), off, rcs))
    log('B 段小结：%d 组，失败 %d' % (total, bad_total))
    return total, bad_total


def main():
    args = set(sys.argv[1:])
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK)
    m = load_sim()
    log('[v327-halfdecode] A/B 逐字节对拍  base=v325-multiplex  new=v327-halfdecode')
    log('hostsim: %s' % HOSTSIM)
    log('')
    ta = tb = (0, 0)
    if '--skip-a' not in args:
        ta = phase_a(m)
    if '--skip-b' not in args:
        tb = phase_b(m)
    log('')
    log('合计：%d 组比对，失败 %d' % (ta[0] + tb[0], ta[1] + tb[1]))
    log('RESULT: %s' % ('PASS 新旧 CORE 输出逐字节全等'
                        if ta[1] + tb[1] == 0 else 'FAIL'))
    with open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LINES) + '\n')
    return 0 if ta[1] + tb[1] == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
