# scratch/ · 你改内核的地方

`ops/radius/v373-ntab/` 是**只读**的（那是我们正在参赛的包，改它会让读数对不上历史）。

要试改内核，先复制：

```bash
cp ops/radius/v373-ntab/op_kernel/radius.cpp handoff/gpt/scratch/<你的名字>.cpp
# 改 handoff/gpt/scratch/<你的名字>.cpp
python3 -B handoff/ours/04_sandbox/suite.py --kernel handoff/gpt/scratch/<你的名字>.cpp
```

期望最后一行：`RESULT: PASS   (0 组不一致 / 共 29)`，本机约 8 秒。

**`PASS` 只证明语义没错，不证明真机能跑。** 沙箱没有时序模型，两个真机 WA 的包
（`v383`/`v384`）当时都是 29/29 PASS。详见 `handoff/ours/04_sandbox/README.md` 的
"它证明什么 / 不证明什么"。

依赖：`python3` + `numpy` + `g++`（`-std=c++17`）。不需要 CANN，不需要 NPU。
