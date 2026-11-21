# -*- coding: utf-8 -*-
"""把 v519 的 WAR 守卫从 S_MTE2 换成 PipeBarrier<PIPE_ALL>（shim 里 HardEvent 无 S_MTE2）。"""
import io

p = r"D:\cann_gcc_2026_mfg\build\_mk519.py"
s = io.open(p, encoding="utf-8").read()

old = '''    guard = ("            // [v519] WAR：块内原始坐标的最后读者现在是**标量复核** ⇒ 覆写前先等标量读完\\n"
             "            SetFlag<HardEvent::S_MTE2>(0);\\n"
             "            WaitFlag<HardEvent::S_MTE2>(0);\\n")'''
new = '''    guard = ("            // [v519] WAR：块内原始坐标的最后读者现在是**标量复核** ⇒ 覆写前先把管道排空\\n"
             "            PipeBarrier<PIPE_ALL>();\\n")'''
assert s.count(old) == 1, "guard anchor"
s = s.replace(old, new, 1)

old2 = """```cpp
SetFlag<HardEvent::S_MTE2>(0); WaitFlag<HardEvent::S_MTE2>(0);
```

语义：等此前标量读全部完成，再允许 DMA 覆写块缓冲。首轮无前序读，这对旗标是空操作。"""
new2 = """```cpp
PipeBarrier<PIPE_ALL>();
```

语义：等此前所有管道（含标量复核）排空，再允许 DMA 覆写块缓冲。用 `PIPE_ALL` 而不是
`SetFlag<HardEvent::S_MTE2>` 的原因：本仓 `_suite_vec` 的 shim 里 `HardEvent` 没有 `S_MTE2`
（实测编译报 `'S_MTE2' is not a member of 'AscendC::HardEvent'`），而 `PipeBarrier<PIPE_ALL>`
在 shim 与真机都存在、强度更高。代价是每块一次全屏障，相对该块 1024 点的向量活可忽略。"""
assert s.count(old2) == 1, "notes anchor"
s = s.replace(old2, new2, 1)

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("generator patched")
