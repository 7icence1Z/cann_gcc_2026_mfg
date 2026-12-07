# -*- coding: utf-8 -*-
"""v2412-c6scalrep 生成器：`!spOK` 臂「逐命中标量插入排序」的**复跑**探针（PASS 型仪器）。

复跑对象（`RadiusGlobalCSR` 阶段 5/6 的 `else`（`!spOK`）臂，父包 L5245–L5346 的标量子路径）：
  逐查询「`qif` 标量回读 → `GatherMask` 压实 → `PIPE_ALL`（V→S）→ 逐命中
  `u.hits.GetValue` + 插入排序 `rw.GetValue/SetValue` ×O(nhx·kk) → `pCN[qi]=cnt`」。

为什么这正好是 c6 的那 33~46%：c6 的 `al64 = 64 < 512` ⇒ 父包 `qsWant == false`
⇒ `qsArm == false`；且 `spOK == false`（`n <= 8192`、`C = 1024`）⇒ c6 **100 % 走本臂的标量路**。
c4 相反（`spOK == true`）⇒ **入臂次数 ≈ 0** ⇒ 天然双向对照，**不需要任何 a.m/a.n/a.k 谓词**。

为什么逐字节不变（全部落点都是死亡数据）：
  · 压实输出 → `u.dd[tq*as)`：`as >= al` 不越槽；父包自己的 `spOK` 臂在**同一位置**就用
    `Duplicate(u.dd, -1.0f, w)` 把整个 `u.dd` 重铺 ⇒ 证明 `CompareScalar` 之后 `dB` 已死；
    下一批距离链 `Adds/Mul/Add` 又整段重铺 `[0, w)`；
  · 排序工作区 → `u.tmp[tq*kk8)`（= `tB`）：只在距离链里当临时量，链后死亡（父包此后不再碰它）；
  · `pCN[qi] = (float)(int32_t)cnt`：与真臂**同址同值**（`qi`/输入全同）⇒ 幂等重写。
  ⇒ 没有新缓冲、没有新越界面、没有新阈值门。

用法： python -X utf8 -B build/v2412_build.py [build|check]
"""
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2412-c6scalrep')
KREL = os.path.join('op_kernel', 'radius.cpp')
KEEP = [
    os.path.join('op_kernel', 'radius.cpp'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
    os.path.join('op_host', 'radius.cpp'),
]
MD5_EXPECT = None       # 首次建成后回填（幂等断言）

# ===== 插入点：`!spOK`（else）臂的第一句之前（父包 L5244/L5245 之间）=====
OLD = '''                    } else {
                    for (int32_t tq = 0; tq < nb; ++tq) {
'''

REP = '''                    // ===== [v2412 · SCALREP] `!spOK` 臂「逐命中标量插入排序」的复跑（结果全丢）=====
                    //   门控 = **本臂自身的入臂条件**（位置即门），不加任何 a.m/a.n/a.k 谓词：
                    //     · c6：`al64 = 64 < 512` ⇒ `qsWant == false` ⇒ `qsArm == false`，`spOK == false`
                    //           ⇒ 100 % 命中 ⇒ 正向定价；
                    //     · c4：`al64 = 256 < 512` 且 `spOK == true` ⇒ 本臂 0 % 命中 ⇒ 负向对照。
                    //   落点全是死亡数据（逐字节相同的算术见 NOTES §3）：
                    //     · 压实输出 → `u.dd[tq*as)`；`CompareScalar` 之后 `dB` 已死（父包自己的 spOK 臂
                    //       就在同一位置 `Duplicate(u.dd, -1.0f, w)` 整段重铺），下一批距离链再铺一遍；
                    //     · 排序工作区 → `u.tmp[tq*kk8)`（`tB`，距离链之后死亡）；
                    //     · `pCN[qi] = cnt` 同址同值（幂等）。
                    //   未复跑：`qsArm` 的 TOP-2 向量子路径（它写 `u.spA/u.spB` = 排池活数据，
                    //   要复跑必须另开≥640 lane 缓冲；且判题 c4/c6 上 `al64 < 512` ⇒ 恒不可达）。
                    {
                        Duplicate(u.tmp.template ReinterpretCast<int32_t>(), (int32_t)-1,
                                  (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                        for (int32_t tq2 = 0; tq2 < nb; ++tq2) {
                            const int64_t qi2 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq2));
                            uint64_t nh2 = 0;
                            LocalTensor<int32_t> hit2 =
                                u.dd[(uint32_t)(tq2 * as)].template ReinterpretCast<int32_t>();
                            GatherMask(hit2, u.ppj.template ReinterpretCast<int32_t>(),
                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq2 * as) / 32)],
                                       true, al, {1, 1, 0, 0}, nh2);
                            PipeBarrier<PIPE_ALL>();      // V→S：压实列表与 `nh2` 可见（与真臂同构）
                            LocalTensor<int32_t> rw2 =
                                u.tmp.template ReinterpretCast<int32_t>()[(uint32_t)(tq2 * kk8)];
                            const int32_t nhx2 = (int32_t)nh2;
                            int32_t cnt2 = 0;
                            if (!(qsArm && (nhx2 > 0) && (nhx2 <= 96))) {
                                for (int32_t t2 = 0; t2 < nhx2; ++t2) {
                                    const int32_t jj2 = (int32_t)RadiusBitsToFloat((uint32_t)hit2.GetValue((uint32_t)t2));
                                    if (a.ignSame && (int64_t)jj2 == qi2) { continue; }
                                    if (cnt2 >= (int32_t)kk) {
                                        if (jj2 >= rw2.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                                        int32_t p2 = (int32_t)kk - 1;
                                        while (p2 > 0 && rw2.GetValue((uint32_t)(p2 - 1)) > jj2) {
                                            rw2.SetValue((uint32_t)p2, rw2.GetValue((uint32_t)(p2 - 1)));
                                            --p2;
                                        }
                                        rw2.SetValue((uint32_t)p2, jj2);
                                    } else {
                                        int32_t p2 = cnt2;
                                        while (p2 > 0 && rw2.GetValue((uint32_t)(p2 - 1)) > jj2) {
                                            rw2.SetValue((uint32_t)p2, rw2.GetValue((uint32_t)(p2 - 1)));
                                            --p2;
                                        }
                                        rw2.SetValue((uint32_t)p2, jj2);
                                        ++cnt2;
                                    }
                                }
                            }
                            pCN[(uint32_t)qi2] = (float)(int32_t)cnt2;
                        }
                        PipeBarrier<PIPE_ALL>();          // 复跑的 S 写/读 全部收口后再进真臂
                    }
'''

EDITS = [('SCALREP', OLD, OLD.split('\n')[0] + '\n' + REP + OLD.split('\n')[1] + '\n')]

BANNED = [
    (r'\bfma', 'FMA'),
    (r'\(float\)\s*\(?\s*\(?uint', '(float)(无符号表达式)'),
    (r'\(float\)\s*\(?\s*\(?unsigned', '(float)(无符号表达式)'),
    (r'PRINTF', 'PRINTF'),
    (r'getenv', 'getenv'),
    (r'SyncAll', 'SyncAll'),
]


def md5(b):
    return hashlib.md5(b).hexdigest()


def build():
    keep_notes = None
    npath = os.path.join(PKG, 'NOTES.md')
    if os.path.isfile(npath):
        keep_notes = io.open(npath, 'rb').read()
    if os.path.isdir(PKG):
        shutil.rmtree(PKG)
    for rel in KEEP:
        os.makedirs(os.path.join(PKG, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(os.path.join(BASE, rel), os.path.join(PKG, rel))
    src = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    assert src.count('\r') == 0
    for key, old, new in EDITS:
        n = src.count(old)
        assert n == 1, 'hunk %s hits %d times' % (key, n)
        src = src.replace(old, new)
    # 禁用构造体检（只查插入块，避免把父包既有代码算进来）
    for pat, name in BANNED:
        hits = [ln.strip() for ln in REP.split('\n') if re.search(pat, ln)]
        assert not hits, '插入块含禁用构造 %s: %r' % (name, hits[:3])
    out = os.path.join(PKG, KREL)
    io.open(out, 'w', encoding='utf-8', newline='').write(src)
    b = io.open(out, 'rb').read()
    assert b.count(b'\r\n') == 0 and b[:3] != b'\xef\xbb\xbf' and b'\xef\xbf\xbd' not in b
    if MD5_EXPECT is not None:
        assert md5(b) == MD5_EXPECT, 'kernel md5 漂了: %s' % md5(b)
    if keep_notes is not None:
        io.open(npath, 'wb').write(keep_notes)
    print('built %s' % out)


def report():
    tot = 0
    for rel in KEEP:
        b = io.open(os.path.join(PKG, rel), 'rb').read()
        tot += len(b)
        bb = io.open(os.path.join(BASE, rel), 'rb').read()
        print('  %-30s %7d B  %s  %s' % (rel.replace(os.sep, '/'), len(b), md5(b),
                                         '=base' if b == bb else 'CHANGED'))
    print('  4 文件合计 %d B (<%d)' % (tot, 390 * 1024))
    ks = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    bs = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    print('  kernel 行数 %d（父包 %d，+%d）' % (ks.count('\n'), bs.count('\n'),
                                               ks.count('\n') - bs.count('\n')))
    print('  CRLF=%d  BOM=%s  FFFD=%d  ctrl=%d' % (
        ks.count('\r\n'), ks[:1] == '\ufeff', ks.count('\ufffd'),
        len([c for c in ks if ord(c) < 0x20 and c not in '\n\t'])))
    for rel in KEEP:
        if rel.endswith('radius.cpp') and 'op_kernel' in rel:
            continue
        got = md5(io.open(os.path.join(PKG, rel), 'rb').read())
        want = md5(io.open(os.path.join(BASE, rel), 'rb').read())
        assert got == want, '%s 不该变' % rel


if __name__ == '__main__':
    act = sys.argv[1] if len(sys.argv) > 1 else 'build'
    if act == 'build':
        build()
        report()
    elif act == 'check':
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2412-c6scalrep'],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        for ln in (r.stdout or '').split('\n'):
            if ln.startswith('c4-') or ln.startswith('c6-') or '[LOCAL COUNT]' in ln:
                print(ln)
