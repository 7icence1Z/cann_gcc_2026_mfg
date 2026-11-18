# v265-zero0

基线 `v255-row0`，**唯一变量 = 探针写出的 `row0` 从 `i` 改成常量 `0`**（`row1` 仍 `-2`）。
目的：直问"golden 那 15% 死槽里是不是判题侧预填的 0"。

* 预期：`0.075`（= 0.15/2）⇒ 是 0；`0`/`1/320` ⇒ 不是。
* 门禁：`python tools/pre_submit.py ops/radius/v265-zero0 --base ops/radius/v255-row0`
* 详见 `NOTES.md`。
