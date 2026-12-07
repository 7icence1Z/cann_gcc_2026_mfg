# -*- coding: utf-8 -*-
"""v2304-c6-batchcast 生成器（幂等）。

血统：ops/radius/v2303-c6-sp512-qs/（= v2285-c3-c6-combo + 两处 kW 闸放开）
唯一变量（4 处锚点，全部在 `RadiusGlobalCSR` 的整池 `spOK` 分支/阶段 5 尾部）：
  A 新增 `rowWB/rowCap/rowW` 三个纯标量（不占 UB）；
  B 批宽钳制 `nb <= 2048/as`（`u.row32` 只有 2048 int32）；
  C 逐查询 `Cast(nc8<=32)` -> 整批一次 `Cast(w<=2048)`，行槽宽 `kk8 -> as`（仅 `rowW` 档）；
  D 阶段 5 尾部行写回按 `rws = rowW ? as : kk8` 取行基址。
门：`rowWB = kW && !kDir && !FP16 && spOK && 0 < as <= 256`（其余所有格/档逐字不变）。

用法：python -B build\\v2304_mk.py
"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2303-c6-sp512-qs')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2304-c6-batchcast')

FILES = [
    ('op_kernel/radius.cpp', '16419c37952d00a51411aa1ed8dc4eef'),
    ('op_host/radius.cpp', '3a9117f4cbec71b55c9dc38203abcd38'),
    ('op_kernel/radius_tiling.h', '1036a15004028cf2b3069319c56a7618'),
    ('op_kernel/tiling_key_radius.h', 'afada4ae46bf3485043760dd0bd40bde'),
]

# ---------------- A：rowW 开关 ----------------
A_OLD = """                LocalTensor<float> dB = u.dd;
                LocalTensor<float> tB = u.tmp;"""

A_NEW = """                // ===== [v2304 · BATCHCAST] 行槽宽 `kk8 -> as`（整批一次 `Cast`）的开关 =====
                //   `u.row32` 只声明 2048 个 int32（`oSR = oR3 + 2048*4`），而批宽 `w = nb*as` 的
                //   既有上界是 `pcap = 4096`（那是 `u.dd`/`u.msk` 的界）⇒ 走整批 `Cast` 时必须把
                //   `nb` 收紧到 `nb*as <= 2048`，否则 `Cast(u.row32, u.dd, ..., w)` 写穿 `oSR`（踩 `sramp`）。
                //   只开三档安全条件：`!kDir`（`k%4==0` 档的行在 UB 里仍按 `kk8` 步长被 L5459 的
                //   `Cast(row64, row32, nb*kk8)` 与 L5474 的 `row64[tq*kk8]` 消费）、`!FP16`（c3 是
                //   `as = ceil256(al)` 档，槽宽可到 768/1024，不得触动）、`as <= 256`（保 `nb >= 8`）。
                //   `rst <= as` 是硬条件：阶段 5 尾部按 `rst*4` B 读一行（`rst = ceil8(kk)`），
                //   `kScal` 档按 `kk` 个 int32 读一行 ⇒ `kk <= rst <= as` 必须成立，否则跨行串味。
                const bool rowWB = kW && (!kDir) && (!FP16) && spOK && (as > 0)
                                   && (as <= 256) && (rst <= as);
                int32_t rowCap = rowWB ? ((int32_t)(2048 / as)) : 64;
                if (rowCap < 1) { rowCap = 1; }
                if (rowCap > 32) { rowCap = 32; }        // `nhv[]/pLane[]` 的记账上界
                bool rowW = false;
                LocalTensor<float> dB = u.dd;
                LocalTensor<float> tB = u.tmp;"""

# ---------------- B：批宽钳制 ----------------
B_OLD = """                    if (nb > rowBo) { nb = rowBo; }
                    if (nb < 1) { nb = 1; }"""

B_NEW = """                    if (nb > rowBo) { nb = rowBo; }
                    if (nb > rowCap) { nb = rowCap; }     // [v2304] `w = nb*as <= 2048`（`u.row32` 只有 2048）
                    if (nb < 1) { nb = 1; }
                    rowW = rowWB;                        // [v2304] 本批是否走"行槽宽 = as + 整批一次 Cast"""

# ---------------- C：整批一次 Cast ----------------
C_OLD = """                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                            const int32_t nhx = (int32_t)nhv[tq];
                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                            const int32_t nc8 = (cnt + 7) & ~7;
                            if (nc8 > 0) {
                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);
                            }
                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }"""

C_NEW = """                        // ===== [v2304 · BATCHCAST] 旧写法：逐查询 `Cast(nc8 <= 32 lane)` =============
                        //   `v2303` 的 c6 已走整池 `spOK`：每批 `nb` 条查询的距离/掩码都批量化了，但压实
                        //   之后仍留 `nb` 条"固定价"`Cast`（每条只搬 <= 32 lane，`64.6 + 0.036*nc8 ≈ 66`）。
                        //   本包在 `rowW` 档换成**一条** `Cast(w <= 2048 lane)`（`64.6 + 0.036*w <= 138`），
                        //   行槽宽随之 `kk8 -> as`，下游只认 `rws`（阶段 5 尾部那一处）。
                        //   正确性：`u.dd` 在 L5243 已被 `Duplicate(-1.0f, w)` 整段铺过 ⇒ 每行 `[nc8, as)`
                        //   恒为 -1，与旧写法"只 Cast 前 nc8、其余交给墊存区的周期掩码丢弃"逐位等价；
                        //   且对 `kW` 恒有 `rst = ceil8(k) <= 32 < as` ⇒ 写墊存区 `rst*4` B 的行内容不变。
                        if (rowW) {
                            Cast(u.row32, u.dd, RoundMode::CAST_NONE, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                        }
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            const int32_t nhx = (int32_t)nhv[tq];
                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                            if (!rowW) {
                                LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                                const int32_t nc8 = (cnt + 7) & ~7;
                                if (nc8 > 0) {
                                    Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);
                                }
                            }
                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                            if ((!rowW) && (tq + 1 < nb)) { PipeBarrier<PIPE_V>(); }
                        }"""

# ---------------- D：阶段 5 尾部行基址 ----------------
D_OLD = """                    if ((!kW) || kDir) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        if (kW && kScal && (!kDir)) {
                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);
                        } else if (kW && (!kDir)) {
                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});"""

D_NEW = """                    // [v2304] 行槽宽：`rowW` 档 = `as`（阶段 5 里一条 `Cast` 铺满整批），否则仍是 `kk8`
                    const int32_t rws = rowW ? as : kk8;
                    if ((!kW) || kDir) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        if (kW && kScal && (!kDir)) {
                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * rws, kk);
                        } else if (kW && (!kDir)) {
                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * rws)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});"""

EDITS = [('A', A_OLD, A_NEW), ('B', B_OLD, B_NEW), ('C', C_OLD, C_NEW), ('D', D_OLD, D_NEW)]

NOTES = u"""# v2304-c6-batchcast

## 血统
`ops/radius/v2303-c6-sp512-qs/`（内核 md5 `16419c37952d00a51411aa1ed8dc4eef`，host `3a9117f4cbec71b55c9dc38203abcd38`）
⇒ 本包 = `v2303`（c6 100% 进整池 `spOK` 批路径，`scal_q = 0`）+ **一处**批量 `Cast`。

## 唯一变量（4 个锚点，全部在 `RadiusGlobalCSR` 的整池 `spOK` 分支 / 阶段 5 尾部）
| 锚点 | 内容 |
|---|---|
| A | 新增 `rowWB = kW && !kDir && !FP16 && spOK && 0 < as <= 256`、`rowCap = 2048/as`（钳到 ≤32）、`bool rowW` —— **纯标量，零 UB 增量** |
| B | 批宽钳制 `nb <= rowCap`（`w = nb*as <= 2048`，`u.row32` 只声明 2048 int32） |
| C | 逐查询 `Cast(nc8<=32)` × nb 条 ⇒ `rowW` 档整批一次 `Cast(w<=2048)`；行槽宽 `kk8 -> as` |
| D | 阶段 5 尾部行写回基址 `tq*kk8 -> tq*rws`（`rws = rowW ? as : kk8`） |

## 为什么这样改是对的（三条）
1. `u.dd` 在压实前已被 `Duplicate(-1.0f, w)` 整段铺过 ⇒ 每行 `[nc8, as)` 恒为 `-1`，整批 `Cast` 后
   与旧写法"只 Cast 前 `nc8` 个、其余靠墊存区周期掩码丢弃"**逐位等价**（未命中查询整行 `-1` 也一致）。
2. `kW` 档 `rst = ceil8(k) <= 32 < as`（c6 `as ∈ {64,128}`）⇒ 写墊存区时仍传 `rst*4` B，行内容不变；
   `nwp = rst/gcd(rst,32)`、周期掩码、阶段 6 的 `GatherMask` 压实全部不动。
3. 三个关闭条件保证**其余所有格/档逐字不变**：`kDir`（`k%4==0` 直写档仍按 `kk8` 行步长被
   `Cast(row64,row32,nb*kk8)` 消费）、`FP16`（c3 的 `as = ceil256(al)` 档）、`as > 256`。

## 为什么不是别的方向（已被本轮证明走不通）
- 平铺 x-slab 臂：c6 `k%8!=0` ⇒ 输出行首字节 `qi*k*8` 对 3/4 的下标不是 32 B 倍数，父包靠
  "垫存区 + `qa=4` 连续行批量写"绕开；而 slab 领查询让本核行号成散点 ⇒ 永远凑不出连续 4 行，
  退回逐命中标量写（`2k*20 = 680~1240` cycle/查询 ⇒ +130~240 µs）⇒ 结构性不可行。
- 抬 `spNmax` / 放开 `RadiusSortCalib`：512 从未被测过，父包失败回 256 是保护，不动。
- UB 广播索引表（16 KB）与 `rst=as` 垫存区（4×）：`ubEnd(DD=2)=188928`、`ubEndR=190976`、上限 192512
  ⇒ 零余量，必须先把 kW 档死平面回收，属包级布局手术，不在本包。

## 预期
`spOK` 每批省 `nb*66 - (64.6+0.036w)` 的压实固定价；c6 `al64 p50 = 128` ⇒ `rowCap = 16`（`al64=64`
的格仍 `rowCap=32`），批级开销因 `nb` 减半略升。净 **≈ −40 ~ −47 cycle/查询 ⇒ 预期 c6 66~70 µs**
（对照 `v2285` 186.8 µs、`v2303` 估 80 µs）`[UNVERIFIED]`。

## 预登记判据（先写后测）
- `build/v2202_suite/run_suite.py` **34/34 PASS**；
- `build/v2304_probe.py` 51 格（含 `k ∈ {12,17,20,30,31}`，即 `k%4==0` 与 `k%4!=0` 两族）**gold diff 全 0**；
- `build/v2304_qn.py`：`scal_q = 0`（c6 六格），且 `spOK_q` 与 `v2303` 逐格相同（本包不许改变路由）；
- 4 文件合计 **< 386 000 B**、`CRLF = 0`、`BOM = 0`；
- 反证条件：以上任一条不过 ⇒ 回滚（尤其 `al64=128` 格的 `rowCap=16` 若让 c6 变慢，说明批级开销主导）。

## 未提交
平台未发（**严禁提交**），本包只有本地 CPU-shim 语义证据与逐格机制计数。
"""


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    # 1) 校验父包 md5（防父包漂移）
    for rel, want in FILES:
        p = os.path.join(PARENT, rel)
        got = md5(open(p, 'rb').read())
        if got != want:
            print('FATAL 父包 md5 不符 %s: %s != %s' % (rel, got, want))
            return 2
    print('父包 md5 全部相符')

    # 2) 读内核并做 4 处替换
    kp = os.path.join(PARENT, 'op_kernel/radius.cpp')
    s = open(kp, 'rb').read().decode('utf-8')
    for tag, old, new in EDITS:
        n = s.count(old)
        if n != 1:
            print('FATAL 锚点 %s 命中 %d 次（应为 1）' % (tag, n))
            return 3
        s = s.replace(old, new)
        print('锚点 %s 替换完成 (+%d B)' % (tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))

    # 3) 落盘（CRLF/BOM 干净）
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    for rel, _ in FILES:
        src = os.path.join(PARENT, rel)
        dst = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            with open(dst, 'w', encoding='utf-8', newline='\n') as f:
                f.write(s)
        else:
            shutil.copyfile(src, dst)
    with open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(NOTES)

    # 4) 自检
    tot = 0
    bad = 0
    for rel, _ in FILES:
        b = open(os.path.join(DST, rel), 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        bom = b.startswith(b'\xef\xbb\xbf')
        if crlf or bom:
            bad += 1
        print('%-32s %8d B  md5 %s  CRLF=%d BOM=%d' % (rel, len(b), md5(b), crlf, int(bom)))
    print('4 文件合计 %d B（限 386000）%s' % (tot, 'OK' if tot < 386000 else 'OVER'))
    print('CRLF/BOM 违规文件数 = %d' % bad)
    if tot >= 386000 or bad:
        return 4
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
