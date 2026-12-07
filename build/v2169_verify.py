# -*- coding: utf-8 -*-
"""v2169 门禁 —— 507015（设备访存错误）根因的**本地可测**断言。

为什么需要它
------------
`build/v2166_verify.py` 的 6 道静态红线 + A/B/C 三编译**看不见**下面这一族错误，因为
`build/v2098_us4/shim2098.h` 的 `DataCopyPad` 是**逐元素标量拷贝**，对 32 B 对齐零校验：

  (R1) `DataCopyPad` 的 **GM 基址必须 32 B 对齐**
       —— 本仓真机记录：`FACTS.md` L5288「`DataCopyPad` 长度够但**基址**非 32 B 对齐」是**原则性限制**；
          `AGENTS.md` §0.5 第 5 条把它列进"已读死"。
  (R2) GM→UB 的 `DataCopyPad` 在 `blockLen < 32 ∧ blockCount > 1` 时**一律语义错**
       —— `FACTS.md` §63.2（探测自检：strided 解交错在 A2 上整族不可用）。

T51 现场：`v2166-c6-csr-kw`（sid `6b0f1c9b85ad43bbe0ee825a`）c1–c5 全 Pass、**c6 `Runtime Error`（ACL 507015）**，
而 c1–c5 的 `k`/`d` 都进不了 `USE_CSR`（`kAny` 要 `k<=63`、`csr_legacy` 要 `k<=31`，c4/c5 是 `k=64`）
⇒ **c6 是 `RadiusGlobalCSR` 的真机首跑**。本门禁在本机把"那一段到底发了多少笔非法 DMA"量出来。

门禁判据（三条同时满足才算 PASS）
--------------------------------
  1. `build/v2169_aln_probe.py` 的门禁段打印 `RESULT: PASS`（继承 6 道静态红线 + A/B/C 逐字节 + 40 核不变式）；
  2. `aln_dump.txt` 里**每一个** exe 退出块都必须是 `非法访存 0 次`；
  3. 至少要有 1 个块记录到 `DataCopyPad` 调用（防止"插桩没生效"造成假绿）。

⚠️ 本门禁证明的是"**不违反本仓真机记录下来的 R1/R2**"，不是"真机一定不报 507015"：
   R1/R2 是归纳自本仓真机读数（`v879` 8/8 Pass 证明 UB→GM 的长度可以非 32 B 倍数），
   仍属 `[VERIFIED-BY-RECORD]`，最终裁决权在判题机。

用法：
    python -X utf8 -B build/v2169_verify.py                 # c6 四档（默认，最快）
    python -X utf8 -B build/v2169_verify.py --all           # 走门的全套形状
    PKG=v2166-c6-csr-kw python -X utf8 -B build/v2169_verify.py
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, 'build', 'v2169_aln_probe.py')
DUMP = os.path.join(ROOT, 'aln_dump.txt')
PKG = os.environ.get('PKG', 'v2166-c6-csr-kw')


def main():
    if os.path.isfile(DUMP):
        os.remove(DUMP)
    print('== v2169 门禁（507015 / 32 B 对齐）==')
    print('   PKG      : %s' % PKG)
    print('   探针     : build/v2169_aln_probe.py')
    print('   判据     : R1 GM 基址 32 B / R2 strided blockLen>=32')
    argv = [sys.executable, '-X', 'utf8', '-B', PROBE]
    if '--all' in sys.argv:
        argv.append('--all')
    p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    log = (p.stdout or '') + (p.stderr or '')
    tail = [ln for ln in log.splitlines() if ln.strip()]
    for ln in tail[-6:]:
        print('   | ' + ln)

    bench_ok = 'RESULT: PASS' in log
    if not os.path.isfile(DUMP):
        print('RESULT: FAIL —— 探针没有产出 aln_dump.txt（插桩未生效，或编译/运行失败）')
        print(log[-3000:])
        return 1
    with io.open(DUMP, encoding='utf-8', newline='') as f:
        dump = f.read()

    blocks = [b for b in dump.split('[ALN] ') if b.strip()]
    blocks = ['[ALN] ' + b for b in blocks]
    bad_sum = 0
    calls = 0
    worst = []
    for b in blocks:
        m = re.search(r'非法访存 (\d+) 次 / 共 (\d+) 次', b)
        if m:
            n = int(m.group(1))
            bad_sum += n
            calls += int(m.group(2))
            if n:
                worst.append((n, int(m.group(2))))
            continue
        m = re.search(r'非法访存 0 次（共记录 (\d+) 次', b)
        if m:
            calls += int(m.group(1))
    nblk = len(blocks)

    print('   退出块   : %d（A 标量链 / B 40 核臂 / C 负对照 / us4 / 模型网格）' % nblk)
    print('   DataCopyPad 记录总数 : %d' % calls)
    print('   非法访存（R1/R2 违规）: %d' % bad_sum)
    if worst:
        print('   违规块 : ' + '，'.join('%d/%d' % (a, b) for a, b in worst))
        print('   —— 违规签名表见 build/v2169_aln_out/probe.log 与 aln_dump.txt')

    if bad_sum == 0 and bench_ok and calls > 0:
        print('RESULT: PASS  (静态红线 + A/B/C 逐字节 + 40 核不变式 + **R1/R2 对齐 0 违规**)')
        return 0
    if not bench_ok:
        print('RESULT: FAIL —— 语义门（v2166_verify）没有 PASS')
        return 1
    if calls == 0:
        print('RESULT: FAIL —— 一个 DataCopyPad 都没记录到，插桩没生效（假绿）')
        return 1
    print('RESULT: FAIL —— 对齐门：%d 次非法 GM 访存（这正解释 c6 的 ACL error 507015）' % bad_sum)
    return 1


if __name__ == '__main__':
    sys.exit(main())
