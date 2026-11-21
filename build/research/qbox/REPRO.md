# 远端 `selftest_qbox_pack.py` 的本地复现（2026-11-21 14:2x，零额度）

来源：`dot/radius-device-batch-20261120` @ `b2d6f954` 的
`handoff/gpt/radius-overnight-20261121/{gen_qbox_pack_smoke.py, gen_bitmap_u16.py, selftest_qbox_pack.py}`。
（本目录只保留**我们的补丁与结论**，上游三份脚本不复制进我们的分支，需要时用 `git show b2d6f954:<path>` 取。）

## 结论

**BITEXACT 5 × 6148 records，两行诊断输出与参考二进制逐字节一致**，`QBOX_EXPECT_COUNTS [2048, 589, 7, 0, 1]`。
⇒ 远端「**同一掩码既压原始下标、又压坐标平面，且两者保序**」这一关，在我们机器上**独立复现通过**。

## 唯一的补丁（不是他的 bug）

第一遍在本机跑是 `AssertionError`，原因**纯属平台**：他比较的是
`subprocess.check_output(binary) == open("qbox_ref.bin","rb").read()`，
而 **Windows 的 stdout 是文本模式**，`0x0A` 会被翻成 `0x0D 0x0A` ⇒ 字节数必然不等。

补丁（两行）：

```diff
-    return std::fwrite(p0,sizeof(*p0),5*6148,stdout)==5*6148?0:1;
+    FILE*f=fopen("out.bin","wb");size_t w=fwrite(p0,sizeof(*p0),5*6148,f);fclose(f);return w==5*6148?0:1;
...
-    assert subprocess.check_output([str(tmp/"a")]) == (tmp/"qbox_ref.bin").read_bytes()
+    subprocess.run([str(tmp/"a")], cwd=str(tmp), check=True)
+    assert (tmp/"out.bin").read_bytes() == (tmp/"qbox_ref.bin").read_bytes()
```

编译侧无告警（`g++ -std=c++17 -Wall -Wextra -Werror`，MinGW-W64 15.2）。

## 我们对它的独立判断（已写进 `handoff/ours/REPLY_1121.md` §17.4）

- 同意「Q64/Q128 不值得上机」（剩余工作量 .94/.98、.65/.77，付掉组装配与写端后必翻负）；
- **Q256/D3 = .49 已经危险**：他自己把组装配、压实指令+fence、**写端**列为未付，
  而写端在我们实测里 ≈35.5 cyc/槽 ⇒ .49 很可能是 .6~.7，够不到 2×；
- ⇒ 唯一值得上机的是 **Q512（.26/.27）**，且必须「先 OUTBIN 逐字节相等、再计时、与 v431 同输入」。
  已排进 `handoff/ours/QUEUE.md` 的 **A6**；GatherMask 调用形态门排 **A7**。
