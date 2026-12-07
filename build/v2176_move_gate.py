# -*- coding: utf-8 -*-
# v2176-c6-bisect-s4: move the `if (kW) return true;` gate from after sync#4 to after sync#3.
# Pure line surgery on ops/radius/v2175-c6-bisect-s6/op_kernel/radius.cpp. LF only, no CR, no ctrl.
import io, sys

SRC = "ops/radius/v2175-c6-bisect-s6/op_kernel/radius.cpp"
DST = "ops/radius/v2176-c6-bisect-s4/op_kernel/radius.cpp"

with io.open(SRC, "rb") as f:
    raw = f.read()
assert b"\r" not in raw, "source has CR"
lines = raw.split(b"\n")            # last element is b'' because file ends with \n
assert lines[-1] == b"", "file does not end with a single LF"

# sanity: the two anchors we rely on (1-based line numbers)
i_sync3 = 4703 - 1                  # "    syncAll();                                   // #3"
assert lines[i_sync3].strip().startswith(b"syncAll();"), lines[i_sync3]
assert b"#3" in lines[i_sync3]
i_head6 = 5297 - 1                  # Stage 6 header comment
assert b"\xe9\x98\xb6\xe6\xae\xb5 6" in lines[i_head6], lines[i_head6]   # "阶段 6"
i_blk0 = 5280 - 1                   # s6 comment block first line
assert b"v2175-c6-bisect-s6" in lines[i_blk0], lines[i_blk0]
i_ret = 5295 - 1                    # "    if (kW) { return true; }"
assert lines[i_ret].strip() == b"if (kW) { return true; }", lines[i_ret]
i_blank = 5296 - 1
assert lines[i_blank].strip() == b"", lines[i_blank]

NEW_BLOCK = [
    "",
    "    // ================= [v2176-c6-bisect-s4 \xc2\xb7 \xe5\x94\xaf\xe4\xb8\x80\xe5\x8f\x98\xe9\x87\x8f] \xe9\x98\xb6\xe6\xae\xb5 1-4 / \xe9\x98\xb6\xe6\xae\xb5 5 \xe4\xba\x8c\xe5\x88\x86\xe9\x97\xb8 =================",
]

# Build the Chinese text in a readable way instead of escaping by hand.
NEW_BLOCK_TXT = u"""    // ================= [v2176-c6-bisect-s4 · 唯一变量] 阶段 1-4 / 阶段 5 二分闸 =================
    //   血统：v2175-c6-bisect-s6 把闸放在阶段 5 的 `sync#4` 之后 ⇒ T56（sid 6b0f40b385ad43bbe04ff52e）
    //   判读为「c6 仍 Runtime Error (ACL error 507015)」⇒ **阶段 6 100% 无罪**。
    //   本包把同一行闸**前移**到阶段 4 的 `sync#3` 之后：`kW` 档整段不执行阶段 5
    //   （不装池 `u.ppx/ppy/ppj`、不排序、不写 `o1` 命中面、不写 `gCN` cnt 面）。
    //   预登记（见 NOTES.md §4）：
    //     (A) c6 仍 RE ⇒ 507015 在**阶段 1-4**。阶段 1-4 里 c6 与 c4（`kW == false`，判题 Pass）
    //         的差异**只有**两处：`c4f == false` 的标量 `RadiusCsrCid`（查询格号走标量而非向量平面）、
    //         `myf == false` 的**浮点**写游标（`cAcc/qAcc` 存 slot，`dst = cMy[cid] + slot`）
    //         ⇒ 下一炮只查这两处（建议：`myf` 去掉 `!kW` 这一项，让 c6 走与 c4 逐位相同的游标）。
    //     (B) c6 变 WA（或 Pass）⇒ 507015 在**阶段 5** ⇒ 下一炮查 `spOK` 排序臂
    //         （`RadiusSortPoolG<2>` / `Sort32` / `MrgSort`）与阶段 5 内那两处 `if (kW)` 的
    //         `RadiusRow64Out` 行写（L5120 / L5257 / L5269）。
    //   干净性：`kW`（`(a.k & 7) != 0`）由 `a.k` 决定，40 个核**逐位相同** ⇒ 不存在"半数核提前
    //     return 卡死 `syncAll`"的风险（本闸之后该函数内不再有 `syncAll`）。
    //   `!kW` 档在本包里**逐字节未动**（判题 c4 的 `kW == false` ⇒ c4 也是恒等变换）。
    //   零性能意图：本包**不指望速度**，只取 Pass/RE/WA 一个三值读数。"""

# splice: delete original block first (higher index), then insert
blk_lines = [t.encode("utf-8") for t in NEW_BLOCK_TXT.split("\n")]
out = lines[:]
del out[i_blk0:i_blank + 1]                      # remove s6 comment block + `if (kW)` + trailing blank
assert out[i_head6 - (i_blank + 1 - i_blk0)].strip() != b"", "sanity"
ins = i_sync3 + 1
out2 = out[:ins] + blk_lines + out[ins:]

data = b"\n".join(out2)
assert b"\r" not in data
assert data.endswith(b"\n")
with io.open(DST, "wb") as f:
    f.write(data)
print("wrote %s bytes" % len(data))
print("lines: %d -> %d" % (len(lines) - 1, len(out2) - 1))
