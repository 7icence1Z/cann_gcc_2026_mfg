# -*- coding: utf-8 -*-
"""[v234] 从 ops/radius/v218-wrapscan 生成 ops/radius/v234-localslot。

唯一语义改动：槽位基址 `slot = i * k` -> `slot = (i - yb) * k`（row0 仍写全局 i）。
另有两处**非语义**的必要配套（契约内都不可达/等价，见 NOTES §1.4/§1.5）：
  ① RadiusRunRange 开头把本核负责的那一段槽位预填 (-1,-1)
     （v218 靠"每查询必写自己那 k 槽"隐含保证未命中槽 = (-1,-1)；localslot 打乱了
     区间归属、尾部没有主人，题面 L257 把未命中槽钉成 (-1,-1)，所以必须显式补）；
  ② 空窗查询（b >= Bx）不写任何槽：它的 k 个槽在 localslot 下会落到**别的批**身上，
     补 (-1,-1) 就是擦掉别人算出的命中；预填已经把它们铺成 -1，值不变。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v234-localslot')
LOG = os.path.join(ROOT, 'build', '_v234_02_make.log')
DIFF = os.path.join(ROOT, 'build', '_v234_02_kernel.diff')

COPY = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
        'op_kernel/CMakeLists.txt', 'op_kernel/radius_tiling.h',
        'op_kernel/tiling_key_radius.h']
KERNEL = 'op_kernel/radius.cpp'

A_OLD = """    const int64_t slot = i * k;
"""
A_NEW = """    // [v234] slots：槽位基址用**查询的批内号** (i - yb) 而不是全局号 i（row0 仍写全局 i）。
    //   yb 来自上层 `const int64_t yb = a.seg ? a.py[b] : 0;`，而 args_.seg = (bx > 1u)
    //   ⇒ bx == 1 时 yb == 0 ⇒ slot == i*k ⇒ 本包与 v218 逐位相同（**构造性**，与 by 无关）。
    //   by >= 2 时每批都从槽 0 起写 ⇒ 后批覆盖前批、且 [最大批长*K, M*K) 整段没人写，
    //   后者由 RadiusRunRange 开头的预填兜底（见那里 [v234] 那段）。
    int64_t slot = (i - yb) * k;
    if (slot < 0) {
        // 契约外兜底：查询 i 按定义落在批 b 内（ptr_y[b] <= i < ptr_y[b+1]）⇒ yb <= i 恒成立，
        // 这一支本不可达。例外只有一个：i < ptr_y[0]（题面 L268 只钉 ptr_y[By] = M，没有钉
        // ptr_y[0] = 0；那种输入下 i 不属于任何批，kernel 的批号会停在 b = 0、yb 可能 > i）。
        // 留着只是为了"那种输入也只落在槽 0，不往 out 之前写"（v218 的 i*k 恒非负、没有这个
        // 风险；localslot 有 ⇒ 必须补，否则是 GM 越界写）。
        slot = 0;
    }
"""

B_OLD = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;
"""
B_NEW = """__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    // [v234] 未命中槽兜底：localslot 下 (i - yb) < i 的查询写到更靠前的槽（与前批重叠），
    //   而 [最大批长*K, M*K) 整段没有任何查询会写。v218 靠"每查询必写自己那 k 槽"隐含满足
    //   题面 L257 的"未命中槽 = (-1,-1)"，本包必须显式预填。每核只填自己那一段
    //   [q0*K, q1*K)：各核区间**互不重叠**、合起来正好铺满 [0, M*K)。
    //   放在 RadiusRunRange（不是一个核只跑一次的 Process）里：judge 上 Process 恰好调它
    //   一次，本地 hostsim 的驱动也是直接调它 ⇒ 两条路径语义相同、本地能看见。
    //   ⚠️ 多核并发时，"某核的查询写进别的核的区间"与"那个核的预填"之间没有同步，
    //      判题机上这一维不确定（本地 hostsim bn=1 是确定升序）；见 NOTES §1.4。
    if (a.q1 > a.q0 && a.k > 0) {
        __gm__ int64_t *p0 = a.o0 + a.q0 * a.k;
        __gm__ int64_t *p1 = a.o1 + a.q0 * a.k;
        const int64_t nfill = (a.q1 - a.q0) * a.k;
        for (int64_t t = 0; t < nfill; ++t) {
            p0[t] = -1;
            p1[t] = -1;
        }
    }
    int64_t b = 0;
"""

C_OLD = """        // 查询行 y[i, :]
        float y0 = 0.0f;
"""
C_NEW = """        // [v234] 空窗查询（b >= Bx）一律**不写**槽：上面已把 xb/xe 都置 0，一个命中也不会有，
        //   但 RadiusScanQuery 收尾仍会把这 k 个槽补成 (-1,-1)。v218 的槽基址是 i*K，那 k 个槽
        //   本来就只有它自己会用，补不补都一样；localslot 的基址是 (i - py[b])*K，空窗查询的槽
        //   会落到**别的批**身上，再补 (-1,-1) 就是把别人算出来的命中擦掉
        //   （cell_diff 的 case04 = bx2/by3 正是这个形态，会差 48 个元素）。
        //   不写即可：预填（N0 段）已把那 k 个槽铺成 -1，题面 L257 的 (-1,-1) 照样成立。
        //   b >= Bx 要求 by > bx（b < by 且 b >= bx）；题面的批划分下 bx == by ⇒ 契约内不可达。
        //   bx == 1 时 seg == false、xb/xe 保持 [0, n) ⇒ 这一支连判都不判
        //   ⇒ A 组（bx == 1，含 by >= 2）仍与 v218 逐位相同。
        if (a.seg && b >= a.bx) {
            continue;
        }
        // 查询行 y[i, :]
        float y0 = 0.0f;
"""

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    say('=' * 94)
    say('[v234] 生成 ops/radius/v234-localslot（底座 v218-wrapscan）')
    say('=' * 94)
    src_k = os.path.join(SRC, KERNEL)
    raw = open(src_k, 'rb').read()
    assert b'\r' not in raw, 'v218 kernel 里有 CR'
    say('底座 kernel : %d B  md5=%s' % (len(raw), md5(raw)))

    keep = {}
    notes = os.path.join(DST, 'NOTES.md')
    if os.path.isfile(notes):
        keep['NOTES.md'] = open(notes, 'rb').read()
        with open(os.path.join(ROOT, 'build', '_v234_NOTES_backup.md'), 'wb') as fh:
            fh.write(keep['NOTES.md'])
    if os.path.isdir(DST):
        # 只清本脚本自己产出的 8 个文件；NOTES.md 等"人写"的文件**不许**被重建脚本带走
        # （2026-11-18 06:5x 踩过：rmtree 把写好的 NOTES.md 一起删了 ⇒ 现在先存后清、写完再放回）
        shutil.rmtree(DST)
        if keep:
            say('NOTES.md 已在清空前备份并将在写完 8 个文件后放回（%d B）' % len(keep['NOTES.md']))
    for rel in COPY:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)

    text = raw.decode('utf-8')
    for nm, old, new in (('A slot', A_OLD, A_NEW), ('B prefill', B_OLD, B_NEW),
                         ('C skip-empty', C_OLD, C_NEW)):
        assert text.count(old) == 1, '%s 锚点 %d 处' % (nm, text.count(old))
        text = text.replace(old, new)
    assert '\r' not in text
    kb = text.encode('utf-8')
    with open(os.path.join(DST, KERNEL), 'wb') as fh:
        fh.write(kb)
    say('新   kernel : %d B  md5=%s  (%+d B)' % (len(kb), md5(kb), len(kb) - len(raw)))
    say('内容行数    : %d (底座 %d)' % (len(text.split('\n')) - 1,
                                    len(raw.decode('utf-8').split('\n')) - 1))

    for rel, blob in keep.items():
        with open(os.path.join(DST, rel), 'wb') as fh:
            fh.write(blob)
    tot = 0
    for rel in COPY + [KERNEL]:
        p = os.path.join(DST, rel)
        b = open(p, 'rb').read()
        tot += len(b)
        same = '<- 与 v218 逐字节相同' if b == open(os.path.join(SRC, rel), 'rb').read() else '<- 已改动'
        say('  %-32s %7d B  %s  %s' % (rel, len(b), md5(b), same if rel != KERNEL else ''))
    say('8 个上传/构建文件合计 : %d B' % tot)
    crlf = {rel: open(os.path.join(DST, rel), 'rb').read().count(b'\r\n') for rel in COPY + [KERNEL]}
    say('CRLF 计数 : %s' % {k: v for k, v in crlf.items() if v})
    say('           （只有 op_host/CMakeLists.txt 带 24 处 CRLF，与 v218/v233 逐字节相同，'
        '门禁 A6 只查 .cpp/.h ⇒ 不算新增；本脚本产出的 kernel 与其它文件 0 CRLF）')

    # 逐行 diff（unified 风格，仅本核两处）
    import difflib
    a = raw.decode('utf-8').split('\n')
    b = kb.decode('utf-8').split('\n')
    d = list(difflib.unified_diff(a, b, fromfile='v218-wrapscan/' + KERNEL,
                                  tofile='v234-localslot/' + KERNEL, lineterm='', n=3))
    with io.open(DIFF, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(d) + '\n')
    add = sum(1 for l in d if l.startswith('+') and not l.startswith('+++'))
    rem = sum(1 for l in d if l.startswith('-') and not l.startswith('---'))
    say('')
    say('diff : +%d / -%d 行（%s）' % (add, rem, os.path.basename(DIFF)))
    say('       hunk 数 = %d（应 3）' % sum(1 for l in d if l.startswith('@@')))
    for l in d:
        if l.startswith('@@'):
            say('       ' + l)
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] build/_v234_02_make.log')
    return 0


if __name__ == '__main__':
    sys.exit(main())
