# -*- coding: utf-8 -*-
"""生成 v830-bseg（cells 臂「建候选」段瘦身）与其反向验证包 v830b-sabotage。

## 怎么做
把基线包 `ops/radius/v810-rowdma2-nof2` **整目录**复制成 `ops/radius/v830-bseg`,
只替换 `op_kernel/radius.cpp` 里的一段客户端代码（`RadiusCellGroup` 的压实段）。
每个替换锚点都 `assert count == 1`；产出再 assert 不含 CRLF；最后打印新内核 md5 + 字节数。

## 唯一变量
旧：`RadiusCellGroup` 里 DD+1 次 `GatherMask`，每次吃 `len`（≤2048）个源 lane。
新：1 次 `GatherMask`（只压**下标**平面）+ DD 次 `Gather`（按刚压出的下标回取坐标），
    每次只吃 `count`（≈25~51）个 lane。lane 体积 5·len → 2·len + DD·count（DD=2）。

## --sabotage
生成 `ops/radius/v830b-sabotage`，把新分支里唯一的那个量（「下标 → 坐标」的 lane 映射）
故意写坏（`+8` lane），用来证明 `build/_suite_cells.py` 真能抓到这条分支。
⚠️ 它**只能**用于反向验证，绝不许发炮。

用法:
    python -X utf8 -B build/cloud24_mk830.py             # 生成 v830-bseg
    python -X utf8 -B build/cloud24_mk830.py --sabotage   # 生成 v830b-sabotage
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC_PKG = 'v810-rowdma2-nof2'
DST_PKG = 'v830-bseg'
DST_PKG_SAB = 'v830b-sabotage'
SRC = os.path.join(ROOT, 'ops', 'radius', SRC_PKG)
DST = os.path.join(ROOT, 'ops', 'radius', DST_PKG)
DST_SAB = os.path.join(ROOT, 'ops', 'radius', DST_PKG_SAB)
KERNEL_REL = os.path.join('op_kernel', 'radius.cpp')

# ---------------------------------------------------------------- 基线事实（先核）
BASE_MD5 = '90e5445ca0792da1bbb4e034989bdb11'   # 小写；131379 B
BASE_BYTES = 131379


# ---------------------------------------------------------------- 要替换的那一段
# 逐字来自 v810 的 op_kernel/radius.cpp（`python -X utf8 -B build/cloud24_mk830_probe.py` 打出的 repr）。
OLD = '''        auto mask = u.mask.ReinterpretCast<uint32_t>();
        uint64_t count=0;
        for (int d=0; d<DD; ++d) {
            auto dest = u.packed(d)[used].ReinterpretCast<int32_t>();
            GatherMask(dest,u.plane(d).ReinterpretCast<int32_t>(),mask,true,(uint32_t)len,{1,1,0,0},count);
        }
        GatherMask(u.packed(3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),
                   mask,true,(uint32_t)len,{1,1,0,0},count);
        PipeBarrier<PIPE_ALL>();
        int end = used+(int)count;
        used = (end+7)&~7;
        for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }
        PipeBarrier<PIPE_ALL>();
'''

NEW = '''        auto mask = u.mask.ReinterpretCast<uint32_t>();
        uint64_t count=0;
        // ===== [v830-bseg · 本包唯一机制变量] 压实只搬"下标平面"，坐标回取只吃 count 个 lane =====
        //   旧：DD+1 次 `GatherMask`，每次都吃 `len`（≤2048）个源 lane ⇒ 每 slab (DD+1)·len 个 gather lane。
        //   新：1 次 `GatherMask`（只压下标，`len` lane）＋ DD 次 `Gather`（坐标，`count` lane）
        //       ⇒ 每 slab 1·len + DD·count 个 gather lane。
        //   等价性：命中 lane 的全局下标 = `serial+st`（刚写进 `u.work`，压实的正是它），
        //     所以"下标 → 坐标"的字节偏移 = (id−st)·4；`GatherMask` 按 lane 升序压实
        //     （掩码 LSB-first，§0.7 第 4 条已真机证实），与下面 sel[j] 的枚举顺序逐项相同
        //     ⇒ `packed(0..DD-1)[used..end)` 与旧写法**逐字节相同**，`RadiusCellExact` 一个字不用改。
        //   为什么这条能省：`GatherMask` 的价 ∝ 源 lane 数（len=2048），`Gather` 的价 ∝ 目标 lane 数
        //     （判题形状 count≈25/51）⇒ 指令条数不变，**lane 体积**从 5·len 掉到 2·len+DD·count。
        //   风险登记：`Adds`/`Muls` 全在 float 域（int32 向量算术真机 RE，§0.5 第 1 条）；
        //     唯一的类型跳变 `Cast<float→int32>` 用的就是 §12.7 已真机跑过的那个形态（v817 8/8 Pass）。
        GatherMask(u.packed(3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),
                   mask,true,(uint32_t)len,{1,1,0,0},count);
        PipeBarrier<PIPE_ALL>();
        const int sel0 = used;              // 本 slab 的第一个空槽（8 对齐 ⇒ 32 B 对齐）
        const int nsel = (int)count;
        int end = used+nsel;
        used = (end+7)&~7;
        for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }
        if (nsel > 0) {
            // lane = id − st，然后 ×4 换字节偏移：两步都在 float 域，值域 <2048·4 无舍入
            Adds(u.term,u.packed(3)[sel0],-(float)st,nsel);
            PipeBarrier<PIPE_V>();
            Muls(u.term,u.term,4.0f,nsel);
            PipeBarrier<PIPE_V>();
            Cast(u.work.ReinterpretCast<int32_t>(),u.term,RoundMode::CAST_ROUND,(int32_t)nsel);
            PipeBarrier<PIPE_V>();
            for (int d=0; d<DD; ++d) {
                Gather(u.packed(d)[sel0],u.plane(d),u.work.ReinterpretCast<uint32_t>(),0u,(uint32_t)nsel);
            }
        }
        PipeBarrier<PIPE_ALL>();
'''

# 反向验证：只把"下标 → 坐标"的 lane 映射写坏（+8 lane），其余一个字不动。
SAB_OLD = 'Adds(u.term,u.packed(3)[sel0],-(float)st,nsel);'
SAB_NEW = 'Adds(u.term,u.packed(3)[sel0],-(float)st+8.0f,nsel);   // ← 故意写坏：坐标取自 lane+8'


def md5(b):
    return hashlib.md5(b).hexdigest()


def read_text(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        return f.read()


def write_text(path, text):
    out = text.encode('utf-8')
    assert b'\r\n' not in out, '%s 产出里出现 CRLF' % path
    assert b'\r' not in out, '%s 产出里出现裸 CR' % path
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with open(path, 'wb') as f:
        f.write(out)


def line_of(text, needle):
    """needle 所在行号（1-based，按 raw-LF 口径）。"""
    i = text.index(needle)
    return text.count('\n', 0, i) + 1


def block_lines(text, start_needle, end_needle):
    a = text.index(start_needle)
    b = text.index(end_needle, a) + len(end_needle)
    return (text.count('\n', 0, a) + 1, text.count('\n', 0, b) + 1)


# ---------------------------------------------------------------- NOTES
NOTES = '''# @PKG@ —— cells 臂「建候选」段：压实只搬下标，坐标回取

**血统**：整目录复制自 `ops/radius/v810-rowdma2-nof2`（纪录包，内核 md5 `@BASEMD5@`、@BASEBYTES@ B），
只改 `op_kernel/radius.cpp` 一处。本包内核 md5 **`@MD5@`**、**@BYTES@ B**（基线 @BASEBYTES@ B，差 @DIFF@ B）。
**状态：未发炮。** 无 sid、无真机读数；下表的 µs 全是 `[UNVERIFIED]` 推算。

## 唯一变量（具体到行）
`op_kernel/radius.cpp` **L@NL0@–L@NL1@**（基线对应 L@OL0@–L@OL1@），函数 `RadiusCellGroup<DD,FP16>`：

| | 旧 | 新 |
|---|---|---|
| 压实指令 | `DD+1` 次 `GatherMask`，每次吃 `len`(≤2048) 个源 lane | `1` 次 `GatherMask`（下标，`len` lane）＋ `DD` 次 `Gather`（坐标，`count` lane） |
| 每 slab gather lane（DD=2） | `3·len` = 6144 | `len + 2·count` ≈ 2048+2·25 = 2098 |
| 每 slab 全载荷 gather lane（含 `RadiusCellLoad` 的 DD 次解交错 `Gather`） | `5·len` = 10240 | `2·len + len + DD·count` ≈ 6194（**−40%**） |
| 新增算术 | — | `Adds`/`Muls`/`Cast` 各 1 条，全是 `count` lane（≈25） |

机制：命中的**全局下标**本来就已经攒在 `u.work`（`serial + st`）里并被压进 `packed(3)`，
所以「lane → 坐标」的映射不必让硬件再按 2048 lane 压一遍 —— 用刚压出的下标算出字节偏移，
再用 `Gather` 只取 `count` 个元素。`packed(0..DD-1)` 的内容与旧写法**逐字节相同**（同序、同下标），
`RadiusCellExact` 与下游一个字不改。

## 为什么不是已封方向
- 不是「写回」族（§0.5 第 4 条 / `v649`/`v650`）：一个字都不碰标量 GM 存。
- 不是「造表向量化」（§0.5 第 1 条 4/4 RE）：新写的 3 条向量指令全是 **float** 域；
  唯一的 `Cast<float→int32>` 是 §12.7 已真机跑过的形态（`v817` 8/8 Pass、precision 全 1）。
- 不是「屏障/flush」（§0.5 第 3 条）：`PIPE_ALL` 条数不变（仍是 2 条/slab），flush 策略不动。
- 不是「网格/空间索引/query-tile」：仍在 cells 臂原位置、扫描序不变。
- 不是「盒测试算术瘦身」：那条我算过，省 4 条 V 指令/slab ≈ 64 cycle / 14.5k cycle per slab ⇒ 0.4%，**不值得发一炮**（见下）。

## 预期增益（全部 `[UNVERIFIED]`，写法=依据+反证条件）
成本模型：`DECOMP_1124.md` 判题密度下 **建候选 = 26%**；判题 c4 `659.090 µs`（v819 同炮读数）⇒ 建候选 ≈171 µs。
`RadiusCellGroup` 的价几乎全是 gather lane（5·len/slab，DD=2 ⇒ ≈1.4 cycle/lane，反解 14.5k cycle/slab）。
压实段 lane 体积 −66%（6144→2098）⇒ 建候选 −40% ⇒
- **c4 `659.090` ⇒ 约 `590 µs`（−10%，`[UNVERIFIED]`）**
- **c5 约 `312.7` ⇒ 约 `290 µs`（−7%，`[UNVERIFIED]`）**
- **c6 不动**（`armWorth` 恒负，c6 根本不进 cells 臂，§12.4）；µs 四格不动（m≤97 ⇒ 不进臂）。
反证条件：若真机 c4 未降到 <620 µs，说明「建候选 26%」或「gather lane 单价」估错，本机制作废。

## 预登记判据（先写死，按它回滚）
1. **`build/_suite_vec.py` 必须 `RESULT: PASS (0 / 29)`**；**`build/_suite_cells.py` 必须 `RESULT: PASS (0 / 8)`**。
   两个套件只证**语义**（A 列标量链 vs B 列向量臂逐字节相等），**不证并发/对齐/性能**，
   也**不许**把 PASS 说成"真机可用"。本机没有 NPU/CANN，编译与计时都做不了。
2. **反向验证必须先成立**：兄弟包 `ops/radius/v830b-sabotage`（同生成器 `--sabotage`，只把 lane 映射写坏 `+8`）
   必须让 `_suite_cells.py` **FAIL**。若它 FAIL 不了 ⇒ 这条新分支在本地门禁里没被执行 ⇒ 本包 PASS 是假读数，
   整包**作废**（`v814` 的教训，§12.5）。
3. 发炮读数口径：只认 **c4/c5 的 µs**（`_read_shot.py` 当场那套）。若 c4 没到 **<620 µs** ⇒ 回滚，不叠加第二发。
4. 判题读数若 **Runtime Error** ⇒ 立刻回滚（最可疑点按顺序：`Gather` 的 `srcBaseAddr=0` 形态、
   `Cast<float→int32>` 的新位置、`Gather` 目标 `count` 非 8 的倍数）。

## 已知残差 / 不能自证的点
- 本包**没有**任何真机/判题读数（`[UNVERIFIED]`）。
- `count` 的判题真值没有实测：c4 用 `n/nc = 20000/80 = 250` 候选/格，c5 用 `61440/40 = 1536` 候选/格；
  按 slab 摊 ⇒ 25 / 51。若实际 `count` 远大于此（命中率 10~20% 是判题口径），收益按比例缩水。
- `Adds`/`Muls` 每 slab 多 2 条 `PIPE_V`，对 gather-bound 段应可忽略，但**没测**。
'''

NOTES_SAB = '''# @PKG@ —— **反向验证包，绝不许发炮**

**血统**：同 `ops/radius/v830-bseg`（同一生成器 `--sabotage`），内核 md5 `@MD5@`、@BYTES@ B。
**唯一差别**：`op_kernel/radius.cpp` **L@NL0@** 把「下标 → 坐标」的 lane 映射故意写坏 ——
`Adds(u.term,u.packed(3)[sel0],-(float)st,nsel)` ⇒ `... -(float)st + 8.0f ...`，
即每个候选的坐标都取自 **lane+8** 那个点（其余一个字不动）。

**用途**：证明 `build/_suite_cells.py` 真能抓到 `v830-bseg` 新增的那条分支。
- 若 `_suite_cells.py` 在**这个包上 FAIL**、在 `v830-bseg` 上 PASS ⇒ 新分支确实被执行，`v830-bseg` 的 PASS 不是空转。
- 若这个包也 PASS ⇒ 新分支没进本地门禁（`v814` 那类假读数，§12.5）⇒ `v830-bseg` 整包作废。
- 顺带可证 `_suite_vec.py`（29 用例，`m≤97` ⇒ 不进 cells 臂）**对本机制完全无感**：它在本包上应当仍然 PASS。

**状态：未发炮**（也不许发）。期望判读：`_suite_cells.py` = FAIL，`_suite_vec.py` = PASS。
'''


def make_notes(pkg, md5v, nbytes, nl0, nl1, ol0, ol1, sabotage):
    tpl = NOTES_SAB if sabotage else NOTES
    txt = (tpl
           .replace('@PKG@', pkg)
           .replace('@MD5@', md5v)
           .replace('@BYTES@', str(nbytes))
           .replace('@BASEBYTES@', str(BASE_BYTES))
           .replace('@BASEMD5@', BASE_MD5.upper())
           .replace('@DIFF@', '%+d' % (nbytes - BASE_BYTES))
           .replace('@NL0@', str(nl0))
           .replace('@NL1@', str(nl1))
           .replace('@OL0@', str(ol0))
           .replace('@OL1@', str(ol1)))
    assert '@' not in txt, '有占位符没替换: %s' % [t for t in txt.split() if '@' in t][:5]
    return txt


def build(dst_pkg, sabotage):
    dst = os.path.join(ROOT, 'ops', 'radius', dst_pkg)
    assert dst_pkg in (DST_PKG, DST_PKG_SAB), dst_pkg
    assert os.path.isdir(SRC), SRC

    # 1) 基线体检（md5/字节数对不上就不许往下走）
    src_kernel = os.path.join(SRC, KERNEL_REL)
    with open(src_kernel, 'rb') as f:
        base_bytes = f.read()
    assert len(base_bytes) == BASE_BYTES, (len(base_bytes), BASE_BYTES)
    assert md5(base_bytes) == BASE_MD5, md5(base_bytes)
    base_text = base_bytes.decode('utf-8')
    assert '\r' not in base_text, '基线里出现 CR'

    # 2) 整目录复制（目标是我自己的新包，允许重建）
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)

    # 3) 只替换客户端代码片段
    text = base_text
    assert text.count(OLD) == 1, '基线里该段出现 %d 次' % text.count(OLD)
    text = text.replace(OLD, NEW, 1)
    if sabotage:
        assert text.count(SAB_OLD) == 1, text.count(SAB_OLD)
        text = text.replace(SAB_OLD, SAB_NEW, 1)

    # 4) 写回（先在内存里核 CRLF，再落盘）
    out = text.encode('utf-8')
    assert b'\r\n' not in out, '产出含 CRLF %d 处' % out.count(b'\r\n')

    write_text(os.path.join(dst, KERNEL_REL), text)

    # 5) 其余 4 个文件必须与基线逐字节相同
    rels = ['NOTES.md', os.path.join('op_host', 'radius.cpp'),
            os.path.join('op_kernel', 'radius_tiling.h'),
            os.path.join('op_kernel', 'tiling_key_radius.h')]
    for rel in rels:
        p = os.path.join(dst, rel)
        assert os.path.isfile(p), p
        if rel == 'NOTES.md':
            continue
        with open(os.path.join(SRC, rel), 'rb') as f:
            a = f.read()
        with open(p, 'rb') as f:
            b = f.read()
        assert a == b, '不该变的文件变了: %s' % rel

    # 6) 行号 + 落 NOTES
    nl0, nl1 = block_lines(text, '        auto mask = u.mask.ReinterpretCast<uint32_t>();\n'
                                 '        uint64_t count=0;\n'
                                 '        // ===== [v830-bseg',
                           '                Gather(u.packed(d)[sel0],u.plane(d),u.work.ReinterpretCast<uint32_t>(),0u,(uint32_t)nsel);')
    ol0, ol1 = block_lines(base_text, '        auto mask = u.mask.ReinterpretCast<uint32_t>();\n'
                                      '        uint64_t count=0;\n'
                                      '        for (int d=0; d<DD; ++d) {\n'
                                      '            auto dest = u.packed(d)[used]',
                              '        for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }')
    write_text(os.path.join(dst, 'NOTES.md'),
               make_notes(dst_pkg, md5(out).upper(), len(out), nl0, nl1, ol0, ol1, sabotage))

    print('== %s ==' % dst_pkg)
    print('  基线  %s  %s B  (md5 %s)' % (SRC_PKG, BASE_BYTES, BASE_MD5.upper()))
    print('  产出  %s  %d B  (md5 %s)   差 %+d B' % (dst_pkg, len(out), md5(out).upper(), len(out) - BASE_BYTES))
    print('  改动  op_kernel/radius.cpp  L%d–L%d   (基线 L%d–L%d)' % (nl0, nl1, ol0, ol1))
    print('  未改  其余 4 个文件与基线逐字节相同（已 assert）')
    return dst


def main():
    sabotage = '--sabotage' in sys.argv[1:]
    build(DST_PKG_SAB if sabotage else DST_PKG, sabotage)
    return 0


sys.exit(main())
