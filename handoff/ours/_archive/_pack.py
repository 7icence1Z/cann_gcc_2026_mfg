# -*- coding: utf-8 -*-
"""_pack.py — 生成 MANIFEST.md、打 zip、复制提示词到交付文件夹。

用法: python -B handoff/_pack.py
产物:
  handoff/radius-gpt/radius_research_pack_20261120.zip
  handoff/radius-gpt/PROMPT_给GPT.md
  handoff/radius-gpt/读我先看.md
"""
import hashlib
import io
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(HERE, 'gpt-radius-research-20261120', 'package')
OUT = os.path.join(HERE, 'radius-gpt')
TOP = 'radius_research_pack'
ZIP = os.path.join(OUT, 'radius_research_pack_20261120.zip')

SKIP_DIRS = {'_out'}
SKIP_EXT = {'.exe', '.o', '.obj'}


def walk():
    for root, dirs, files in os.walk(PKG):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() in SKIP_EXT:
                continue
            p = os.path.join(root, f)
            yield os.path.relpath(p, PKG).replace('\\', '/'), p


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    files = list(walk())
    if not files:
        raise SystemExit('package 目录是空的')
    # 1) MANIFEST.md
    lines = [
        '# MANIFEST · 包内文件清单',
        '',
        '> 生成时间以产物为准；`md5` 用于校验完整性。',
        '> 所有文本文件均为 **UTF-8 + LF**。',
        '',
        '| 文件 | 字节 | md5 |',
        '|---|---|---|',
    ]
    total = 0
    for rel, p in files:
        if rel == 'MANIFEST.md':
            continue
        sz = os.path.getsize(p)
        total += sz
        lines.append('| `%s` | %d | `%s` |' % (rel, sz, md5(p)))
    lines += ['', '**合计 %d 个文件 / %d 字节（约 %.0f KB，不含 MANIFEST.md 自身）。**'
              % (len(files) - 1, total, total / 1024.0), '']
    man = os.path.join(PKG, 'MANIFEST.md')
    with io.open(man, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines))
    print('MANIFEST.md: %d 文件 / %d B' % (len(files) - 1, total))

    # 2) zip
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    n = 0
    with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, p in list(walk()):        # 重新枚举，把 MANIFEST.md 也纳入
            z.write(p, TOP + '/' + rel)
            n += 1
    print('ZIP: %s  (%d entries, %d B)' % (ZIP, n, os.path.getsize(ZIP)))

    # 3) 提示词 copy
    src = os.path.join(PKG, 'PROMPT_给GPT.md')
    dst = os.path.join(OUT, 'PROMPT_给GPT.md')
    shutil.copyfile(src, dst)
    print('PROMPT: %s (%d B)' % (dst, os.path.getsize(dst)))

    # 4) 读我先看.md
    head = io.open(src, encoding='utf-8').read()
    note = u'''# 读我先看（2 分钟）

这个文件夹里有两样东西：

| 文件 | 用途 |
|---|---|
| `radius_research_pack_20261120.zip` | **完整科研包**（上下文 + 读数 + 已关闭方向 + 代码 + 语义沙箱 + 交付格式）。解压后顶层目录 `radius_research_pack/`。 |
| `PROMPT_给GPT.md` | **整段复制**给远端 GPT 的提示词（不要改写）。 |

## 怎么用

1. 把 zip 上传/交给对面的 GPT 环境，让它解压（它需要能读文件；如果只能聊天，把
   `00_START_HERE.md`、`01_context/14_entry_ledger.md`、`02_tasks/20_T1_launch_cost.md`、`05_report_format.md`
   这四个文件的内容粘给它，并把提示词里的"文件顺序"一段改述为"我把四个文件贴给你"）。
2. 再把 `PROMPT_给GPT.md` 的**全部内容**作为第一条消息发过去。
3. 它如果给你写的补丁，先在本机跑沙箱（`04_sandbox/README.md`），再按包里的发炮纪律决定发不发。

## 包里最值钱的三样

- `01_context/14_entry_ledger.md`：固定代价的**全部原始读数**（含我们三次失败的解释路径）。
- `01_context/13_closed_directions.md`：40+ 条已关闭方向 —— **不读这个，它一定会重提其中几条**。
- `02_tasks/20_T1_launch_cost.md`：主任务，含我们 6 条候选机制与"最该被推翻的假设"。

## 包内沙箱（本机可跑，不需要 NPU）

```
cd radius_research_pack/04_sandbox
python3 -B suite.py            # 29/29 逐字节 A/B，8 秒
```
'''
    with io.open(os.path.join(OUT, '读我先看.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(note)
    print('读我先看.md 已写')
    return 0


if __name__ == '__main__':
    sys.exit(main())
