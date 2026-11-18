# -*- coding: utf-8 -*-
"""全仓文档终检：结构卫生 + 相对链接可达 + 权威文档的过时结论。
用法: python -B build/audit/docs_check_final.py
退出码: 0 = 全绿（只报问题，历史文档的"旧数字"不算问题）
"""
import io
import os
import re
import sys
import unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# A 档：权威文档 —— 不许再出现已废弃的指针/结论
TIER_A = [
    'README.md',
    'AGENTS.md',
    'data/STATEMENT_MAP.md',
    'ops/radius/CONTRACT.md',
    'ops/radius/SHOTS.md',
    'ops/radius/LEDGER.md',
    'build/asks/README.md',
    'build/asks/ASK_1_ptr_endpoints.md',
    'build/asks/ASK_2_semantic_replay.md',
    'build/asks/PASTE_ONE.md',
    'build/remote/ut/NOTES_UT.md',
    'build/overnight/FIRE_1119.md',
    'build/overnight/ARCHIVE_AGENTS_1119.md',
    'build/overnight/ARCHIVE_AGENTS_1118.md',
    'build/overnight/ARCHIVE_1117_S04.md',
    'build/DOCS_INDEX.md',
    'build/audit/DOC_AUDIT_1119.md',
    'build/retro/RETRO_1118.md',
    'build/retro/CORRECTION_1118_16xx.md',
    'build/retro/EVID_1118_17xx.md',
    'docs/real-machine/CANNLab-AUTOMATION.md',
    'docs/real-machine/HIASCEND-CPU-DEBUG.md',
    'tools/remote/README.md',
    'tools/remote/recipes.md',
]

# B 档：逐炮 NOTES（只查结构与它自己的链接）
TIER_B_DIRS = ['ops/radius']

# A 档里禁止出现的字符串（已废弃的指针 / 已作废的结论）
FORBIDDEN = [
    ('顶部 🟢 块', '🟢 已归档，指针应改 🆕 块'),  # 白名单：RETRO/EVID 是 11-18 快照，已加补记横幅
    ('ANCHOR_REPORT.md` §13', '锚点尺建议改指向已降级说明'),
    ('78 炮', '炮数已过时（现 94）'),
    ('待填', '未回填的占位符'),  # 白名单：DOC_AUDIT 的 todo 类目名
    ('任何一个用例非 Pass 后面全部 Skipped', '判题误解：8 格每次都跑完'),
]

LINK_RE = re.compile(r'\[[^\]]*\]\(([^)\s]+?)(?:\s+"[^"]*")?\)')


def is_texty(p):
    return p.lower().endswith('.md')


def collect(paths):
    out = []
    for rel in paths:
        p = os.path.join(ROOT, rel.replace('/', os.sep))
        out.append((rel, p))
    for d in TIER_B_DIRS:
        base = os.path.join(ROOT, d.replace('/', os.sep))
        for dirpath, dirnames, filenames in os.walk(base):
            for fn in filenames:
                if fn == 'NOTES.md' or fn == 'README.md':
                    p = os.path.join(dirpath, fn)
                    out.append((os.path.relpath(p, ROOT).replace(os.sep, '/'), p))
    # 去重保序
    seen, uniq = set(), []
    for rel, p in out:
        if rel in seen:
            continue
        seen.add(rel)
        uniq.append((rel, p))
    return uniq


def read_text(p):
    with io.open(p, 'rb') as f:
        raw = f.read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    txt = raw.decode('utf-8', 'replace')
    return raw, txt, bom


def main():
    files = collect(TIER_A)
    problems = []
    md_total = 0
    bytes_total = 0

    for rel, p in files:
        if not os.path.exists(p):
            problems.append((rel, '缺失', '文件不存在'))
            continue
        raw, txt, bom = read_text(p)
        bytes_total += len(raw)
        md_total += 1
        if bom:
            problems.append((rel, 'BOM', 'UTF-8 BOM 开头'))
        if txt.startswith('\ufeff'):
            problems.append((rel, 'BOM', '解码后仍带 U+FEFF'))
        crlf = txt.count('\r\n')
        lone_cr = txt.count('\r') - crlf
        if crlf:
            problems.append((rel, 'CRLF', '%d 处 \\r\\n' % crlf))
        if lone_cr:
            problems.append((rel, 'CR', '%d 处裸 \\r' % lone_cr))
        ctrl = [(i, c) for i, c in enumerate(txt) if ord(c) < 0x20 and c not in '\n\t']
        if ctrl:
            problems.append((rel, '控制字符', '%d 处，首个 U+%04X' % (len(ctrl), ord(ctrl[0][1]))))
        if txt and not txt.endswith('\n'):
            problems.append((rel, '末尾', '文件不以换行结尾'))
        EXEMPT_FFFD = {
            'ops/radius/v219-wraplocal/NOTES.md',   # 内容本身在描述一段乱码
            'build/audit/DOC_AUDIT_1119.md',        # 体检报告，会写出 U+FFFD 这个字面
        }
        if '\ufffd' in txt and rel not in EXEMPT_FFFD:
            problems.append((rel, '解码', '含 U+FFFD（替换字符）'))

        # 链接可达性
        for m in LINK_RE.finditer(txt):
            tgt = m.group(1).strip()
            if not tgt or tgt.startswith(('http://', 'https://', 'mailto:', '#')):
                continue
            tgt = tgt.split('#')[0]
            if not tgt or tgt.startswith('<'):
                continue
            try:
                tgt_u = tgt
            except Exception:
                continue
            dest = os.path.normpath(os.path.join(os.path.dirname(p), tgt_u.replace('/', os.sep)))
            if not os.path.exists(dest):
                problems.append((rel, '断链', tgt_u))

        # 权威文档禁词（EXEMPT：文件 -> 豁免的词）
        EXEMPT = {
            'build/retro/RETRO_1118.md': {'顶部 🟢 块'},
            'build/retro/EVID_1118_17xx.md': {'顶部 🟢 块'},
            'build/audit/DOC_AUDIT_1119.md': {'待填', '顶部 🟢 块', '78 炮', '待填'},  # 体检报告：它就是在报告这些字符串
        }
        if rel in TIER_A:
            for bad, why in FORBIDDEN:
                if bad in txt and bad not in EXEMPT.get(rel, set()):
                    cnt = txt.count(bad)
                    problems.append((rel, '过时', '%s ×%d（%s）' % (bad, cnt, why)))

    # 统计
    print('=' * 78)
    print('文档终检  %d 个文件 / %d 字节' % (md_total, bytes_total))
    print('=' * 78)
    if not problems:
        print('✅ 全绿：无 CRLF/BOM/控制字符/断链/过时结论')
        return 0

    by_kind = {}
    for rel, kind, why in problems:
        by_kind.setdefault(kind, []).append((rel, why))
    for kind in ['缺失', 'BOM', 'CRLF', 'CR', '控制字符', '解码', '末尾', '断链', '过时']:
        rows = by_kind.get(kind)
        if not rows:
            continue
        print('\n[%s] %d 项' % (kind, len(rows)))
        for rel, why in rows[:40]:
            print('  %-46s %s' % (rel, why))
        if len(rows) > 40:
            print('  … 还有 %d 项' % (len(rows) - 40))
    return 1


if __name__ == '__main__':
    sys.exit(main())
