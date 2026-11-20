# -*- coding: utf-8 -*-
"""从**骨架自己的代码**里读出 UB 预算表（DESIGN §e 的数字不能手算，必须来自编译产物）"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

MAIN = r'''
#include <cstdio>
int main() {
    const long long Ns[] = {64, 128, 1024, 2048, 4096, 8192, 9536, 11904};
    for (long long n : Ns) {
        segvec::Plan p2 = segvec::MakePlan<2>(n);
        segvec::Plan p3 = segvec::MakePlan<3>(n);
        printf("n=%6lld  DD2: np=%6lld rep=%4lld total=%7lld  |  DD3: np=%6lld rep=%4lld total=%7lld  %s\n",
               n, (long long)p2.np, (long long)p2.rep,
               (long long)segvec::DesignTotalBytes<2>(n),
               (long long)p3.np, (long long)p3.rep,
               (long long)segvec::DesignTotalBytes<3>(n),
               (segvec::DesignTotalBytes<3>(n) <= 196608) ? "ok" : "OVER");
    }
    // 扫描出"能装进 192 KiB"的最大 n（64 的倍数）
    for (int DD = 2; DD <= 3; ++DD) {
        long long best = 0;
        for (long long n = 64; n <= 200000; n += 64) {
            long long t = (DD == 2) ? (long long)segvec::DesignTotalBytes<2>(n)
                                    : (long long)segvec::DesignTotalBytes<3>(n);
            if (t <= 196608) { best = n; } else { break; }
        }
        printf("DD=%d: 192 KiB 能装下的最大 n（64 对齐）= %lld\n", DD, best);
    }
    printf("VEC_CHUNK=%lld 每相位冗余区 = 4*CHUNK*(DD+1) => DD2 %lld B / DD3 %lld B\n",
           (long long)segvec::VEC_CHUNK,
           4 * (long long)segvec::VEC_CHUNK * 3, 4 * (long long)segvec::VEC_CHUNK * 4);
    return 0;
}
'''


def main():
    core = SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex',
                                         'op_kernel', 'radius.cpp'))
    shim = io.open(os.path.join(ROOT, 'build', 'vec_shim.h'), 'r', encoding='utf-8').read()
    seg = io.open(os.path.join(HERE, 'vecseg_core.h'), 'r', encoding='utf-8').read()
    tu = '\n'.join([SIM.PRELUDE, SIM.HALF_REF, shim, 'using namespace AscendC;',
                    core, seg, '#define SEGVEC_GATE_STRIDE 8', MAIN])
    path = os.path.join(HERE, '_plan_tu.cpp')
    io.open(path, 'w', encoding='utf-8', newline='\n').write(tu)
    exe = os.path.join(HERE, '_plan.exe')
    p = subprocess.run([r'C:\mingw64\bin\g++.exe', '-O1', '-std=c++17', '-w', '-o', exe, path],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write(p.stderr)
        raise SystemExit('编译失败')
    q = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(q.stdout)
    print(q.stderr)


if __name__ == '__main__':
    main()
