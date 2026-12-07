# -*- coding: utf-8 -*-
"""[v2217-c4c5-ignlane] generator -- local only, NO SUBMIT.

Port the verified `v2167-c4-ignlane` scalar single-lane `ignore_same_index` mask
onto the current live baseline `v2202-c5-cidfold` (byte-for-byte copy first).

Insert-only by construction: the v2202 distance-domain 6-op chain is kept
verbatim as the `r2 >= 1e29` fallback; the new scalar arm is inserted *before*
it and one closing brace is added after it.  Nothing else in the kernel moves.

Usage: python -X utf8 -B build/v2217_make.py [--check]
       --check  : verify the package is already the expected output, do not write
Exit 0 == OK.
"""
import difflib
import hashlib
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2202-c5-cidfold')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2217-c4c5-ignlane')
REL = os.path.join('op_kernel', 'radius.cpp')

ANCHOR = '                    if (spOK && a.ignSame) {\n'
TAIL = ('\n                    }\n'
        '                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);')

# ---------------------------------------------------------------- new arm text
NEW_ARM = '''\
                        // ===== [v2217 · IGNLANE] `ignore_same_index`：距离域 13-op 罚链 → 标量单 lane 屏蔽 =====
                        //   逐字移植 `v2167-c4-ignlane`；v2202 的 `as = al`（v2177）不改本式语义（槽宽 = al，精确对齐）。
                        //   代数化（见 NOTES.md §2）：设 p = u.ppj[lane] 为整数、q = qi，
                        //     t = (p-q)^2 属于 {0,1,4,...} ⇒ Mins(t,1) = [t==0 ? 0 : 1] ⇒ (t-1)*(-1e30) = [t==0 ? +1e30 : 0]
                        //   ⇒ 整条 6-op 链的净效果**恰好**是 `dB[lane] += 1e30 当且仅当 u.ppj[lane] == qi`。
                        //   `RadiusSortPoolG` 之后 `u.ppj[0, real)` 是 j **严格升序**（L3666 `Muls(dd, ppj, -1)`，
                        //   该 Sort32/MrgSort 腿为降序 ⇒ `-j` 降序 = `j` 升序；哨兵 `ppj == -1` 的键被压成
                        //   `-1e30` ⇒ 落**尾部** `[real, al)`）⇒ `ppj == qi` 至多命中 1 个 lane，二分即得；
                        //   qi 不在池里 ⇒ hit = -1 ⇒ 不写，与旧链“什么也不加”**同义**。
                        //   屏蔽值 3.0e38f：旧链给的是 `0 + 1e30 = 1e30`；只要 `r2 < 1e29` 两者都 > r2 ⇒ 掩码逐 bit 相同。
                        //   `r2 >= 1e29` ⇒ **回退旧链**（判题 r <= 2 ⇒ 结构上到不了；旧链保留 ⇒ 语义零风险）。
                        //   `pLane[16]` 上界由 v2202 自己的闸门给出：`TbB = pcap/as; if (TbB > 16) TbB = 16;`
                        //   ⇒ `1 <= nb <= 16` 恒成立（as = al 属于 [64,704]、pcap = 4096/2048；as=64 时预钳值 64 被压回 16）。
                        if (a.r2 < 1.0e29f) {
                            int32_t pLane[16];
                            for (int32_t ts = 0; ts < nb; ++ts) {
                                const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                                const float qf = (float)qi2;
                                int32_t lo = 0, hi = real - 1, hit = -1;
                                while (lo <= hi) {
                                    const int32_t mid = (lo + hi) >> 1;
                                    const float pv = u.ppj.GetValue((uint32_t)mid);
                                    if (pv == qf) { hit = mid; break; }
                                    if (pv < qf) { lo = mid + 1; } else { hi = mid - 1; }
                                }
                                pLane[ts] = hit;
                            }
                            SetFlag<HardEvent::V_S>(0);   // 距离链写 dB 结束 → 标量写单 lane
                            WaitFlag<HardEvent::V_S>(0);
                            for (int32_t ts = 0; ts < nb; ++ts) {
                                if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f); }
                            }
                            SetFlag<HardEvent::S_V>(0);   // 标量写 dB → CompareScalar 向量读
                            WaitFlag<HardEvent::S_V>(0);
                        } else {
'''
CLOSE_ELSE = '\n                        }'   # inserted *before* TAIL's own leading newline


def patch_text(text):
    if 'IGNLANE' in text:
        raise SystemExit('ERROR: kernel already patched')
    if text.count(ANCHOR) != 1:
        raise SystemExit('ERROR: anchor count = %d (want 1)' % text.count(ANCHOR))
    if text.count(TAIL) != 1:
        raise SystemExit('ERROR: tail count = %d (want 1)' % text.count(TAIL))
    i = text.index(ANCHOR) + len(ANCHOR)
    j = text.index(TAIL)
    return text[:i] + NEW_ARM + text[i:j] + CLOSE_ELSE + text[j:]


def diff_stats(old, new):
    sm = difflib.SequenceMatcher(None, old.split('\n'), new.split('\n'), autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    dele = sum(o[2] - o[1] for o in ops)
    ins = sum(o[4] - o[3] for o in ops)
    return len(ops), dele, ins


def main():
    check = '--check' in sys.argv
    src_k = os.path.join(SRC, REL)
    dst_k = os.path.join(DST, REL)
    old = open(src_k, encoding='utf-8', newline='').read()
    if check:
        new = open(dst_k, encoding='utf-8', newline='').read()
        want = patch_text(old)
        if new != want:
            raise SystemExit('ERROR: package kernel != expected patch output')
        print('CHECK OK  %s  %d B  md5=%s'
              % (REL, len(new.encode('utf-8')), hashlib.md5(new.encode('utf-8')).hexdigest()))
        return 0
    # copy the three other upload files byte-for-byte (target already created by copytree)
    if not os.path.isdir(DST):
        raise SystemExit('ERROR: target dir missing; copy the package first')
    for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
        a = open(os.path.join(SRC, rel), 'rb').read()
        b = open(os.path.join(DST, rel), 'rb').read()
        if a != b:
            raise SystemExit('ERROR: non-variable file differs: ' + rel)
    new = patch_text(old)
    with open(dst_k, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new)
    hunks, dele, ins = diff_stats(old, new)
    print('hunks=%d  -%d/+%d lines  %+d B  md5=%s' % (
        hunks, dele, ins, len(new.encode('utf-8')) - len(old.encode('utf-8')),
        hashlib.md5(new.encode('utf-8')).hexdigest()))
    if hunks != 2 or dele != 0:
        raise SystemExit('ERROR: not an insert-only 2-hunk patch')
    print('WROTE %s' % dst_k)
    return 0


if __name__ == '__main__':
    sys.exit(main())
