# -*- coding: utf-8 -*-
"""v2308-c3-fast：在 **v2307-c4c6-combo（T102 判题包）** 上落 c3 的一行 `postS` 开关。

父 = `ops/radius/v2307-c4c6-combo/`（判题 8/8 Pass，sid `6b10dfa485ad43bbe0e4d5a4`）
唯一变量 = 与 `v2306` 完全同一行（`build/v2306_mk.py` 的 OLD -> NEW）：
    postS = spOK && !useHalo && (DD==3 ? qn<=16 : qn<=8)
 -> postS = spOK && !useHalo && !((DD==2) && FP16) && (DD==3 ? qn<=16 : qn<=8)

用法：python -B build\\v2308_mk.py
"""
import hashlib
import importlib.util
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2307-c4c6-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2308-c3-fast')

FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def md5(b):
    return hashlib.md5(b).hexdigest()


def load_m6():
    spec = importlib.util.spec_from_file_location('m6', os.path.join(ROOT, 'build', 'v2306_mk.py'))
    m6 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m6)
    return m6


def main():
    m6 = load_m6()
    par = dict((rel, open(os.path.join(PARENT, rel), 'rb').read()) for rel in FILES)
    for rel in FILES:
        print('父 %-30s %7d B  md5 %s' % (rel, len(par[rel]), md5(par[rel])))
    # 只有内核与 v2304 不同，三个头/host 必须逐字节同（证明这一炮只动内核）
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        assert md5(par[rel]) == md5(open(os.path.join(ROOT, 'ops', 'radius', 'v2304-c6-batchcast', rel), 'rb'
                                         ).read()), rel + ' 与 v2304 不同'
    s = par['op_kernel/radius.cpp'].decode('utf-8')
    n = s.count(m6.OLD)
    if n != 1:
        print('FATAL postS 锚点命中 %d 次' % n)
        return 2
    s = s.replace(m6.OLD, m6.NEW)
    print('postS 锚点替换完成')

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    for rel in FILES:
        dst = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            with open(dst, 'w', encoding='utf-8', newline='\n') as f:
                f.write(s)
        else:
            with open(dst, 'wb') as f:
                f.write(par[rel])
    notes = m6.NOTES.replace(
        u'`ops/radius/v2304-c6-batchcast/`（内核 md5 `df7329fc8a9486c87d384919494e6bb0`，host `3a9117f4cbec71b55c9dc38203abcd38`）',
        u'`ops/radius/v2307-c4c6-combo/`（T102 判题包，sid `6b10dfa485ad43bbe0e4d5a4`，8/8 Pass；'
        u'内核 md5 `%s`）' % md5(par['op_kernel/radius.cpp'])).replace(
        u'⇒ 本包 = `v2304`（= `v2285` + c6 整池 `spOK` 解锁 + 整批一次 `Cast`）+ **一行** `postS` 闸。',
        u'⇒ 本包 = `v2307`（c4/c5 的判题在跑版本）+ **一行** `postS` 闸；'
        u'三个头文件与 `op_host` 与 `v2307` **逐字节相同**（生成器断言）。').replace(
        u'⚠️ **依赖**：`v2306` 的 c6 半边就是 `v2304` 的。若 T102 判 `v2304` 的 c6 不成立，本包不可单独发炮，\n'
        u'应改为在 `v2285` 上重出 c3-only 版（同样的这一行，`NOTES` 的机制段不变）。',
        u'⚠️ **依赖**：T102 已判 8/8 Pass，本包直接长在它上面（v2306 是同一行长在 `v2304` 上的旧壳，已作废）。')
    with open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(notes)

    tot = 0
    bad = 0
    for rel in FILES:
        b = open(os.path.join(DST, rel), 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        bom = b.startswith(b'\xef\xbb\xbf')
        bad += 1 if (crlf or bom) else 0
        print('%-32s %8d B  md5 %s  CRLF=%d BOM=%d' % (rel, len(b), md5(b), crlf, int(bom)))
    print('4 文件合计 %d B（限 386000）' % tot)
    print('RESULT: ' + ('OK' if (tot < 386000 and not bad) else 'FAIL'))
    return 0 if (tot < 386000 and not bad) else 4


if __name__ == '__main__':
    sys.exit(main())
