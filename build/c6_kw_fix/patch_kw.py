# -*- coding: utf-8 -*-
"""c6 · kW 修复补丁（P0）：把 `kW`（k % 8 != 0）从「排序位置」口径整体翻回「查询 id」口径。

用法（只对新包执行，绝不碰冻结包）：
    set PKG=v2166-c6-csr-kw
    python -X utf8 -B build\\c6_kw_fix\\patch_kw.py [--dry]

设计文档：build/c6_kw_fix/DESIGN.md（§4.1 逐处前后代码 + §5 32B 论证 + §6 不变量）
本脚本只做**字面锚点**替换：每一处都必须恰好出现声明的次数，否则整包不落盘（先全量检查再写）。
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FROZEN = ('v2157-c6-csr-optc', 'v2136-c2-thin-unlock')
PKG = os.environ.get('PKG', '').strip()
DRY = '--dry' in sys.argv

#   PKGROOT=<绝对/相对路径> 可绕过 `ops/radius/<PKG>` 约定（本地预演用：指向 build/ 下的副本）
PKGROOT = os.environ.get('PKGROOT', '').strip()
PKGDIR = os.path.abspath(PKGROOT) if PKGROOT else os.path.join(ROOT, 'ops', 'radius', PKG)
KERNEL_REL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
HOST_REL = os.path.join(PKGDIR, 'op_host', 'radius.cpp')

# ---------------------------------------------------------------- 内核硬改（必须全中）
K_EDITS = [
    # ① 放开准入：允许 k % 8 != 0
    ('K1 kAny 放开 (k&7)==0', 1,
     '!FP16 && ((a.k & 7) == 0) && (a.k >= 1)',
     '!FP16 && (a.k >= 1)'),

    # ③ 查询平面一律留 o0
    ('K2 qsMin 恒 = nqA', 1,
     'const int32_t qsMin = (kW && o1A) ? 0 : (int32_t)nqA;',
     'const int32_t qsMin = (int32_t)nqA;   // [v2166] `kW` 同样把查询面留在 o0：'
     '搬去 o1 会被阶段 5 的 o1 行写踩掉（阶段 5 内无屏障）'),

    # ④ 五处 pCN -> id 口径
    ('K3 pCN #1 (L4993)', 1,
     'pCN[(uint32_t)(kW ? ps : qi)] = (float)(int32_t)cnt;',
     'pCN[(uint32_t)qi] = (float)(int32_t)cnt;      // [v2166] `gCN` 恒按查询 id 索引'),
    ('K4 pCN #2 (L5099)', 1,
     'pCN[(uint32_t)(kW ? (int64_t)(qbase + q + tq) : qi)] = (float)(int32_t)cnt;',
     'pCN[(uint32_t)qi] = (float)(int32_t)cnt;      // [v2166] id 口径'),
    ('K5 pCN #3/#4 (L5159/L5204)', 2,
     'pCN[(uint32_t)(kW ? (int64_t)(qbase + q) : qi)] = (float)(int32_t)cnt;',
     'pCN[(uint32_t)qi] = (float)(int32_t)cnt;      // [v2166] id 口径'),
    ('K6 pCN #5 (L5234, 空行)', 1,
     'pCN[(uint32_t)(kW ? (int64_t)(qbase + t0 + t) : qi)] = 0.0f;',
     'pCN[(uint32_t)qi] = 0.0f;                     // [v2166] id 口径'),

    # ⑤ o0 落盘：kW 逐行按 id（!kW 走 else，三条语句与改前逐字相同）
    ('K7 o0 落盘 kW 逐行', 1,
     '            RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);\n'
     '            DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),\n'
     '                        {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});\n',
     '            if (kW) {\n'
     '                //   [v2166] `gCN` 已按 id 索引 ⇒ 本批就是 **id 连续块** [q0+tb, q0+tb+nb)，\n'
     '                //   逐行落到 `o0 + id*kk`。行宽 `kk*8` 不是 32 B 整倍数（`kW` 的定义），\n'
     '                //   整块 DMA 仅在相位 0 时合法 ⇒ 走 `RadiusRow64Out`（任意字节相位安全）。\n'
     '                for (int32_t r2 = 0; r2 < nb; ++r2) {\n'
     '                    RadiusRow64Out(gO0, a.o0, (int64_t)(q0 + tb + r2) * kk,\n'
     '                                   u.row64()[(uint32_t)(r2 * kk8)], (int32_t)kk);\n'
     '                }\n'
     '            } else {\n'
     '                RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);\n'
     '                DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),\n'
     '                            {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});\n'
     '            }\n'),

    # ⑥ 死码里的残值读（防御性）
    ('K8 死码 u.qif -> id', 1,
     '                const int64_t qi = kW ? (int64_t)(int32_t)u.qif.GetValue((uint32_t)r2)\n'
     '                                      : (q0 + tb + r2);',
     '                //   [v2166] 本分支不可达（`rowB*kk8 <= 2048` 在 pcap=4096 下恒真，见 DESIGN §6.3）；\n'
     '                //   此处 `u.qif` 是阶段 5 的残值（cell 局部窗口），任何情况下都不能当 id 读。\n'
     '                const int64_t qi = q0 + tb + r2;'),
]

# ---------------------------------------------------------------- host 硬改
H_EDITS = [
    ('H1 kAny_h 放开 (k&7)==0', 1,
     '((k & 7) == 0) && (k >= 1) && (k <= 63)',
     '(k >= 1) && (k <= 63)'),
]

# ---------------------------------------------------------------- 注释修正（容错）
K_COMMENTS = [
    ('KC1 阶段6 KEYFIX3 假注释', 1,
     '    //   [v2157 · KEYFIX3] 周期掩码 / `(rowB/qa)*qa` 量化 **都随 o0 批量写一起删除**：\n'
     '    //   `o0` 也改成逐行按 id 写（`RadiusRow64Out`），不再有「批首址要对齐」这回事。',
     '    //   [v2166] `kW` 的 `o0` 是**逐行按 id** 落盘（`RadiusRow64Out`），`!kW` 是整块按 id 落盘；\n'
     '    //   `qa` 量化仍保留，它只用于把批首址对齐到 32 B 以内的行相位（不是正确性前提）。'),
    ('KC2 KEYFIX2/kW 禁用 vecOut0 假注释', 1,
     '    //   [v2157 · KEYFIX3] `kW` 禁用 vecOut0：那条链把行号 `qifB` 取成「排序位置 `q0+tb+r2`」，\n'
     '    //   而 `out` 两个面都是**按查询 id** 索引的（见下面 A/B 差异）。`kW` 改走逐行标量构行 + 逐行写。',
     '    //   [v2166] `vecOut0` 对 `kW` 与 `!kW` **通用**：行号恒为 `q0+tb+r2`，'
     '`u.dd` 也恒按 id 取。\n'
     '    //   差异只剩落盘：`!kW` 整块 `DataCopyPad`，`kW` 逐行 `RadiusRow64Out`。'),
]

H_COMMENTS = [
    ('HC1 KEYFIX8 假注释', 1,
     '        //   [v2157 · KEYFIX8] `(k % 8) == 0` 与 kernel `kAny` 逐字镜像：本包新增许可只放 `!kW`。\n'
     '        //   `kW` 形状需要「按 id 逐行写 `o0`」，而本包未能在 40 线程本地环境下拿到稳定 id\n'
     '        //   ⇒ 回退制量链（对而慢），不拿错结果去判题。旧门 `csr_legacy` 逐字未动。',
     '        //   [v2166] 不再限制 `(k % 8) == 0`：`gCN` 改成按**查询 id** 索引后，`kW` 的阶段 6\n'
     '        //   完全不需要 σ（`gQJ`），`o0` 逐行按 id 落盘（`RadiusRow64Out`，任意相位安全）。\n'
     '        //   仍与 kernel `kAny` 逐字镜像；旧门 `csr_legacy` 逐字未动。'),
]


def apply(text, edits, tag, strict):
    ok = True
    for name, cnt, old, new in edits:
        got = text.count(old)
        if got != cnt:
            print('  [%s] %-34s 期望 %d 处，实得 %d 处' % ('FAIL' if strict else 'WARN', name, cnt, got))
            if strict:
                ok = False
            continue
        text = text.replace(old, new)
        print('  [ OK ] %-34s %d 处' % (name, cnt))
    return text, ok


def main():
    if not PKG:
        print('ERROR: 需要 PKG=<新包名>'); return 2
    if PKG in FROZEN:
        print('ERROR: %s 是冻结包，拒绝打补丁（AGENTS 远端规则）' % PKG); return 2
    kp = os.path.join(ROOT, KERNEL_REL) if not os.path.isabs(KERNEL_REL) else KERNEL_REL
    hp = os.path.join(ROOT, HOST_REL) if not os.path.isabs(HOST_REL) else HOST_REL
    for p in (kp, hp):
        if not os.path.isfile(p):
            print('ERROR: 找不到 %s' % p); return 2
    stale = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'applied_%s.txt' % PKG)
    if os.path.exists(stale):
        print('ERROR: %s 已打过（存在 %s），拒绝二次执行' % (PKG, stale)); return 2

    kraw = open(kp, 'rb').read()
    hraw = open(hp, 'rb').read()
    ktxt = kraw.decode('utf-8')
    htxt = hraw.decode('utf-8')

    print('== 内核 %s (%d B) ==' % (KERNEL_REL, len(kraw)))
    ktxt, ok1 = apply(ktxt, K_EDITS, 'K', True)
    ktxt, _ = apply(ktxt, K_COMMENTS, 'KC', False)
    print('== host %s (%d B) ==' % (HOST_REL, len(hraw)))
    htxt, ok2 = apply(htxt, H_EDITS, 'H', True)
    htxt, _ = apply(htxt, H_COMMENTS, 'HC', False)

    if not (ok1 and ok2):
        print('\nRESULT: ABORT（有硬改未命中，一个字节都没写）'); return 1

    kb = ktxt.encode('utf-8'); hb = htxt.encode('utf-8')
    if DRY:
        print('\n[dry] 内核 %d -> %d B (%+d)，host %d -> %d B (%+d)'
              % (len(kraw), len(kb), len(kb) - len(kraw), len(hraw), len(hb), len(hb) - len(hraw)))
        print('RESULT: DRY OK'); return 0

    for path, data in ((kp, kb), (hp, hb)):
        if b'\r\n' in data:
            print('ERROR: %s 含 CRLF，拒绝写入' % path); return 1
        with open(path, 'wb') as f:
            f.write(data)
    tot = sum(len(open(os.path.join(dp, f), 'rb').read())
              for dp, _, fs in os.walk(PKGDIR) for f in fs
              if f.endswith(('.c', '.h', '.cpp')))
    with open(stale, 'w', newline='\n') as f:
        f.write('pkg=%s kernel=%d host=%d total=%d\n' % (PKG, len(kb), len(hb), tot))
    print('\n内核 %d -> %d B (%+d)，host %d -> %d B (%+d)，4 文件合计 %d B（上限 390000）'
          % (len(kraw), len(kb), len(kb) - len(kraw), len(hraw), len(hb), len(hb) - len(hraw), tot))
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
