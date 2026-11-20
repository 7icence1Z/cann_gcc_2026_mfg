# -*- coding: utf-8 -*-
"""修两处：
① `v353-bigmk/NOTES.md` 里写了第 151 炮的 sid ⇒ `shots.py collect()` 按目录名 sorted() 先到先得，
   把 151 炮改名到了 v353 名下（AGENTS §4④ 的台账陷阱）。**包内只许写自己那一发的 sid**，别人一律用包名。
② 把 151 炮读数补进 `v351-gm-inplace/NOTES.md` §5（含它**自己**的 sid）。
③ 把 `build/shotlog.tsv` 那一行从 v353-bigmk 改回 v351-gm-inplace（collect() 会扫 tsv 本身，不改就自我延续）。
"""
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SID151 = '6aff775185ad43bbe049ca94'

# ---------- ① v353 NOTES：抹掉别人的 sid ----------
p = os.path.join(ROOT, 'ops', 'radius', 'v353-bigmk', 'NOTES.md')
t = io.open(p, encoding='utf-8', newline='').read()
bad = '第 151 炮 `v351-gm-inplace`（sid `%s`，06:25:20）' % SID151
assert bad in t, 'v353 NOTES 锚点未命中'
t = t.replace(bad, '第 151 炮 `v351-gm-inplace`（06:25:20；**包内不写别人的 sid**，见 AGENTS §4④）')
assert SID151 not in t
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('① v353 NOTES 清理完成 -> %d B' % len(t.encode('utf-8')))

# ---------- ② v351 NOTES §5 ----------
p = os.path.join(ROOT, 'ops', 'radius', 'v351-gm-inplace', 'NOTES.md')
t = io.open(p, encoding='utf-8', newline='').read()
assert '## 5 第 151 炮真机读数' not in t
add = '\n'.join([
    '',
    '## 5 第 151 炮真机读数（sid `%s`，2026-11-20 06:25:20）' % SID151,
    '',
    '| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |',
    '|---|---|---|---|---|---|---|---|---|',
    '| status | Pass | Pass | **Runtime Error** | Skipped | Skipped | Skipped | Skipped | Skipped |',
    '| µs | 48.494 | 17.780 | — | — | — | — | — | — |',
    '| precision | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |',
    '',
    '**结论（一句话）：in-place 也没救 —— 而 in-place 恰是 v344 真机 8/8 的逐字原样',
    '⇒ 压实调用的「形状」无罪；`v350`/`v351` 两次崩塌的共同分母在别处。**',
    '',
    '- 已归零：`GatherMask` 的 `dst != src0`（第 150 炮）与 in-place（本炮）**都崩** ⇒ 不是「怎么写 GatherMask」。',
    '- 已归零：`v350` 删掉的三处（探针 1 / 独立 `mk32` 句柄 / 标量清掩码位）—— 本炮里同样不存在，崩因不变 ⇒ 三者本就无罪。',
    '- 与 v344 对账后剩下的**唯一量差 = 掩码落点大小**（v344 `VEC_SCH = 1024 B`；我方 `LV_MK = 288 B`）',
    '  ⇒ 第 152 炮 `v353-bigmk`（唯一变量 = `LV_MK` 288 → 1024）06:56:00 武装。',
    '- c1/c2 与第 144 炮同量级（46.247 / 17.203 ⇒ 48.494 / 17.780，+4.9% / +3.4%，在仪器噪声内）',
    '  ⇒ 本包改动对未碰的格零影响，读数可信。',
    '',
])
io.open(p, 'w', encoding='utf-8', newline='\n').write(t.rstrip() + '\n' + add)
print('② v351 NOTES 补 §5 -> %d B' % len((t.rstrip() + '\n' + add).encode('utf-8')))

# ---------- ③ shotlog.tsv 那一行改回 v351 ----------
p = os.path.join(ROOT, 'build', 'shotlog.tsv')
lines = io.open(p, encoding='utf-8').read().rstrip('\n').split('\n')
hit = [i for i, l in enumerate(lines) if SID151 in l]
assert len(hit) == 1, hit
i = hit[0]
cols = lines[i].split('\t')
print('   before:', cols[1], '|', cols[0])
cols[1] = 'v351-gm-inplace'
lines[i] = '\t'.join(cols)
io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
print('③ shotlog 第 %d 行 -> %s' % (i + 1, cols[1]))
