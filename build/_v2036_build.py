# -*- coding: utf-8 -*-
# =====================================================================
# [v2036] 生成器：复制 v2032b 包 -> 插入 c6 UB-xbucket 臂 -> 注释裁剪 -> 尺寸/换行自检
#   用法: python -X utf8 -B build/_v2036_build.py [--notrim]
#   铁律: 不跑 git；不改任何既有包；输出只落在 ops/radius/v2036-c6-ubxband/
# =====================================================================
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2032b-csr-sortpool-fix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2036-c6-ubxband')
KREL = os.path.join('op_kernel', 'radius.cpp')
TARGET = 350000         # kernel 字节目标（总 4 文件 <= 373 563 B）
LIMIT = 385000          # 4 个上传文件总字节硬上限（提交侧 < 390 KB，留 5 KB 余量）
UPLOAD_SUFFIX = ('_tiling.h', 'tiling_key_radius.h')


def read(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def write(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    notrim = '--notrim' in sys.argv

    # ---- 0. 复制（先删目标包，保证幂等）----
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    # 复制后统一 LF
    for dp, _dn, fn in os.walk(DST):
        for f in fn:
            p = os.path.join(dp, f)
            if p.lower().endswith(('.cpp', '.h', '.md', '.txt')):
                b = open(p, 'rb').read()
                if b'\r\n' in b:
                    open(p, 'wb').write(b.replace(b'\r\n', b'\n'))

    kp = os.path.join(DST, KREL)
    src = read(kp)
    n0 = len(src)

    # ---- 1. 插入新臂（在本包 `#ifdef RADIUS_HAVE_VEC` 块内，`RadiusUbDirect` 之前）----
    sys.path.insert(0, os.path.join(ROOT, 'build'))
    import _v2036_arm as ARM
    anchor = '// ======== [v1982 \u00b7 \u6a21\u5757 M3] UB \u76f4\u626b\u81c2'
    cnt = src.count(anchor)
    if cnt != 1:
        raise SystemExit('anchor count = %d (want 1)' % cnt)
    src = src.replace(anchor, ARM.ARM + '\n' + anchor, 1)

    # ---- 2. 插入调度行（只在 `!SMALL_US && !USE_CSR` 那一块里）----
    disp_old = ('    if constexpr (!SMALL_US && !USE_CSR) {\n'
                '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n')
    cnt = src.count(disp_old)
    if cnt != 1:
        raise SystemExit('dispatch anchor count = %d (want 1)' % cnt)
    disp_new = ('    if constexpr (!SMALL_US && !USE_CSR) {\n'
                '        // [v2036] \u672c\u53d1\u552f\u4e00\u53d8\u91cf\uff1ac6 \u5355\u6279 1D x \u5206\u6876\u7a84\u5e26\u81c2\uff08\u5e76\u5217\u5728\u65e7\u81c2\u524d\uff0c'
                '\n        //   \u95e8\u5185\u81ea\u5e26\u4e0e `RadiusUbDirect` \u9010\u5b57\u540c\u6784\u7684\u5168\u5957 fail-closed\uff0c'
                '\n        //   \u4efb\u4e00\u6761\u4e0d\u6210\u7acb\u90fd\u65e0\u635f\u9000\u56de\u65e7\u81c2\uff09\u3002\n'
                '        if (RadiusC6UbXBand<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
                '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n')
    src = src.replace(disp_old, disp_new, 1)

    # ---- 3. 注释裁剪：只删"整行独立注释"，每块保留第一行；新臂整块豁免 ----
    ins_start = src.find(ARM.ARM)
    ins_end = ins_start + len(ARM.ARM)
    if notrim:
        write(kp, src)
    else:
        # 只裁"整行独立注释"：按**块长降序**逐块删掉除首行外的续行，删到字节目标为止。
        #   ⇒ 长的散文块先被压缩，短而尖锐的行内说明全部保留；新臂整块豁免。
        lines = src.split('\n')
        n_pre = src[:ins_start].count('\n')
        n_arm = src[ins_start:ins_end].count('\n')
        frozen = set(range(n_pre, n_pre + n_arm))      # 新臂的行号（0 基）
        blocks = []
        i = 0
        nline = len(lines)
        while i < nline:
            if i in frozen or not lines[i].strip().startswith('//'):
                i += 1
                continue
            j = i
            while j + 1 < nline and (j + 1) not in frozen and lines[j + 1].strip().startswith('//'):
                j += 1
            blocks.append((j - i + 1, i, j))            # (块长, 起, 止)
            i = j + 1
        dele = set()
        cur_bytes = len(src.encode('utf-8'))
        for blen, b0, b1 in sorted(blocks, reverse=True):
            if cur_bytes <= TARGET:
                break
            for ln in range(b0 + 1, b1 + 1):
                if ln in dele:
                    continue
                dele.add(ln)
                cur_bytes -= len(lines[ln].encode('utf-8')) + 1
        out = [ln for k, ln in enumerate(lines) if k not in dele]
        write(kp, '\n'.join(out))
        print('trim: %d standalone-comment continuation lines removed, blocks=%d'
              % (len(dele), len(blocks)))

    # ---- 4. 自检：LF / 尺寸 / 调度唯一性 ----
    body = read(kp)
    crlf = body.count('\r\n')
    files = []
    for dp, _dn, fn in os.walk(DST):
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, DST).replace('\\', '/')
            files.append((rel, os.path.getsize(p)))
    up = [x for x in files if x[0].endswith(UPLOAD_SUFFIX) or
          x[0] in ('op_kernel/radius.cpp', 'op_host/radius.cpp')]
    tot = sum(s for _r, s in up)
    print('--- v2036 build ---')
    print('kernel lines      : %d' % body.count('\n'))
    print('kernel bytes      : %d (src was %d, +%d)' % (len(body.encode('utf-8')), n0, len(body.encode('utf-8')) - n0))
    print('CRLF count        : %d  (must be 0)' % crlf)
    for r, s in sorted(files):
        print('  %-40s %8d' % (r, s))
    print('upload 4 files    : %d / %d  (headroom %d)' % (tot, LIMIT, LIMIT - tot))
    print('C6UbXBand calls   : %d (want 1 dispatch)' % body.count('RadiusC6UbXBand<DD, FP16>(a,'))
    print('C6UbXBand defs    : %d (want 1)' % body.count('inline bool RadiusC6UbXBand('))
    ok = (crlf == 0 and tot < LIMIT and
          body.count('RadiusC6UbXBand<DD, FP16>(a,') == 1 and
          body.count('inline bool RadiusC6UbXBand(') == 1)
    print('RESULT(build): %s' % ('OK' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
