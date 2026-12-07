# -*- coding: utf-8 -*-
"""c4sel_mkdel：生成 5 个「块删除梯子」仪器包（v2390-delA .. v2394-delE）。

每个包 = `ops/radius/v2335-us4-fma` 的整目录副本 + `op_kernel/radius.cpp` 里**恰好一处**块删除/短路。
不改任何既有包 / 既有 build 脚本 / host 侧。

用法：python -X utf8 -B build/c4sel_mkdel.py [--only delA]
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

# ---------------------------------------------------------------- delA ------
A_OLD = (
    '            Duplicate(u.ppx, POISON, al);\n'
    '            Duplicate(u.ppy, POISON, al);\n'
    '            Duplicate(u.ppz, POISON, al);\n'
    '            Duplicate(u.ppj, -1.0f, al);\n'
)
A_NEW = (
    '            Duplicate(u.ppx, POISON, al);\n'
    '            Duplicate(u.ppy, POISON, al);\n'
    '            // [v2390-delA] 仪器炮（唯一变量）：DD==2 时 u.ppz 在单元臂里**从不被读**\n'
    '            //   · 距离累加 L5149 `src = (d==0)?ppx:((d==1)?ppy:ppz)` 只在 d==2 取到，而 d < DD ⇒\n'
    '            //     D=2 永不取；`RadiusSortPoolG` 里 z 平面那条 Gather 也在 `if (DD == 3)` 内。\n'
    '            //   · L4056 注释：DD==2 的 ppz「不读不写」（与 cidA..cidE 同地址）⇒ 本发只是白写 32 B。\n'
    '            //   ⇒ 把这一发投毒收进 `DD == 3`，对 D=2 是**逐位语义保持**的净删除。\n'
    '            if (DD == 3) { Duplicate(u.ppz, POISON, al); }\n'
    '            Duplicate(u.ppj, -1.0f, al);\n'
)

# ---------------------------------------------------------------- delB ------
B_OLD = '        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐\n'
B_NEW = (
    '        // [v2391-delB] 仪器炮（唯一变量）：**阶段 5 整段短路** —— 把本格点集当作「空」。\n'
    '        //   `real = 0` ⇒ 三条 `if (real > 0 ...)` 全假 ⇒ 直接落到 L5466 的「空格」臂\n'
    '        //   （逐查询铺满 -1 行 + `pCN[qi] = 0`）⇒ 输出 = 全 (-1,-1)：语义必错、结构合法、不越界。\n'
    '        //   被删掉的真活：9/27 run 合并 + 每 run 坐标 DMA + 整池排序 + 逐查询 8 条距离算术 +\n'
    '        //   CompareScalar + GatherMask 压实 + 计数 Cast + 逐命中取下标 + 两条标量兜底臂。\n'
    '        //   读数含义：Δ(c4 µs) 是阶段 5 的**下界**（空格臂的 -1 行填充仍在跑）。\n'
    '        real = 0;\n'
    '        used = 0;\n'
    '        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐\n'
)

# ---------------------------------------------------------------- delC ------
C_OLD = (
    '                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);\n'
    '                DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);\n'
    '                if (DD == 3) {\n'
    '                    DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);\n'
    '                }\n'
    '                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);\n'
    '                PipeBarrier<PIPE_ALL>();\n'
    '                // ===== [v2041] 查询维批处理：`Tb` 条查询铺进同一轮宽 op（对齐 `RadiusCellExactFast`）=====\n'
)
C_NEW = (
    '                // [v2392-delC] 仪器炮（唯一变量）：删掉本批的查询**坐标** DMA（D=2 两发 / D=3 三发）。\n'
    '                //   只改这一处 = 阶段 5 的 **spOK 臂**（L5106 那个 `for (qp ...)`）；\n'
    '                //   useHalo 臂（L5380）与非 spOK 兜底臂（L5422）一字未动 ⇒ c4 只走本臂。\n'
    '                //   `qif` 那发**必须留**：`qi = u.qif.GetValue()` 是 `pCN[qi]` 的下标，删了会越界写。\n'
    '                //   `u.qcb` 留上一批残值 ⇒ 距离/命中数全错；批数、每个查询的指令条数、\n'
    '                //   `al/real/used` 全部一字不变 ⇒ 隔离的是「每批 2~3 发 DataCopyPad + 落地等待」。\n'
    '                //   附带混淆（必须扣）：残值可能使 nhx==0 ⇒ `nc8==0` ⇒ 少一条 Cast/查询（≤1 op）。\n'
    '                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);\n'
    '                PipeBarrier<PIPE_ALL>();\n'
    '                // ===== [v2041] 查询维批处理：`Tb` 条查询铺进同一轮宽 op（对齐 `RadiusCellExactFast`）=====\n'
)

# ---------------------------------------------------------------- delD ------
D_OLD = (
    '    // ================= 阶段 6：读本核行区间的 cnt → sync#5 → 写 out0 行 =================\n'
    '    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);\n'
)
D_NEW = (
    '    // ================= 阶段 6：[v2393-delD 仪器炮] 整段短路（不写了）=================\n'
    '    //   从本行到函数末尾 `return true;` 之前的**整段写回**全部 `#if 0` 掉：\n'
    '    //   ① gCN 的 cnt 读；② kW 压实臂（GatherMask+Cast+DataCopyPad gO1）；\n'
    '    //   ③ vecOut0 的槽坡道/行偏移表预建；④ 逐批 out0 行写（Cast+RPAD+DataCopyPad gO0）。\n'
    '    //   ⇒ **输出一行不写**（每格必错、Pass 必掉），判题机仍逐格量 µs。\n'
    '    //   跨核安全：本分支无数据相关条件 ⇒ 40 核一致跳过 sync#5，同步序列不分叉。\n'
    '    //   ⚠ sync#5 原本在 L5511（gCN 读之后）——这里连 gCN 读一起跳过，故 #if 0 从本行起。\n'
    '#if 0\n'
)
D_END_OLD = (
    '        SetFlag<HardEvent::MTE3_V>(0);        // 下一批 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完\n'
    '        WaitFlag<HardEvent::MTE3_V>(0);\n'
    '    }\n'
    '    PipeBarrier<PIPE_ALL>();\n'
    '    return true;\n'
    '}\n'
)
D_END_NEW = (
    '        SetFlag<HardEvent::MTE3_V>(0);        // 下一批 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完\n'
    '        WaitFlag<HardEvent::MTE3_V>(0);\n'
    '    }\n'
    '#endif\n'
    '    // [v2393-delD] 阶段 6 已整段短路：本核一行输出都不写\n'
    '    PipeBarrier<PIPE_ALL>();\n'
    '    return true;\n'
    '}\n'
)

# ---------------------------------------------------------------- delE ------
E_OLD = (
    '                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);\n'
    '                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);\n'
    '                if (DD == 3) {\n'
    '                    DataCopyPad(u.ppz[wr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);\n'
    '                }\n'
)
E_NEW = (
    '                // [v2394-delE] 仪器炮（唯一变量）：删掉每个 run 的**坐标平面** DMA（D=2 两发 / D=3 三发）。\n'
    '                //   `gSJ` 的 j 平面那发必须留（payload 下标要合法）；`wr` 累进、`ccnt`、`(ccnt+7)&~7`\n'
    '                //   全部一字不变 ⇒ `used / real / al64 / nsl / spOK 门` 与基线**逐位相同**，\n'
    '                //   只有池里的 x/y 是上一格残值 ⇒ 结果错但**成本结构不变**。\n'
    '                //   ⇒ 隔离的是「每格 `nsl` 个 run × 2（D=2）/ 3（D=3）发坐标 DataCopyPad 的发射 + 落地等待」：\n'
    '                //     这是**按次**付费，与「DMA 总字节 ≤3%」不冲突（字节少、发射多）。\n'
)

PKGS = [
    ('v2390-delA', 'v2390-delA', [(A_OLD, A_NEW)], 'delA'),
    ('v2391-delB', 'v2391-delB', [(B_OLD, B_NEW)], 'delB'),
    ('v2392-delC', 'v2392-delC', [(C_OLD, C_NEW)], 'delC'),
    ('v2393-delD', 'v2393-delD', [(D_OLD, D_NEW), (D_END_OLD, D_END_NEW)], 'delD'),
    ('v2394-delE', 'v2394-delE', [(E_OLD, E_NEW)], 'delE'),
]


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    only = None
    if '--only' in sys.argv:
        only = sys.argv[sys.argv.index('--only') + 1]
    for name, dirn, edits, tag in PKGS:
        if only and only != tag:
            continue
        dst = os.path.join(ROOT, 'ops', 'radius', dirn)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(BASE, dst)
        kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
        with io.open(kp, encoding='utf-8') as f:
            txt = f.read()
        assert '\ufffd' not in txt
        for old, new in edits:
            n = txt.count(old)
            assert n == 1, '[%s] anchor count=%d: %r' % (name, n, old[:70])
            txt = txt.replace(old, new)
        with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
        raw = open(kp, 'rb').read()
        assert b'\r\n' not in raw and not raw.startswith(b'\xef\xbb\xbf')
        body = raw.decode('utf-8')
        assert '\ufffd' not in body
        bad = [c for c in body if ord(c) < 0x20 and c not in '\n\t']
        assert not bad, 'ctrl chars: %r' % bad
        lines = body.split('\n')
        marks = [i + 1 for i, l in enumerate(lines) if ('[%s]' % name) in l]
        print('== %-12s  %8d B  md5=%s  marker lines=%s'
              % (name, len(raw), md5(kp), marks))
        for f2 in FILES:
            print('   %-28s %s  %8d B'
                  % (f2, md5(os.path.join(dst, f2)),
                     os.path.getsize(os.path.join(dst, f2))))


if __name__ == '__main__':
    main()
