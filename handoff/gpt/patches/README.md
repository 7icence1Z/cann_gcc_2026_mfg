# patches/ · 你的补丁放这里

命名：`NN_<短名>.patch`（例：`01_drop_dt_x_template.patch`），**一个动作一个文件**。

要求：

1. unified diff，能通过 `git apply --check`（基线是 `ops/radius/v373-ntab/` 下的文件）。
2. 路径以 `a/` `b/` 开头、仓库相对，例如：
   ```
   --- a/ops/radius/v373-ntab/op_kernel/radius.cpp
   +++ b/ops/radius/v373-ntab/op_kernel/radius.cpp
   ```
3. 文件头注释写清四件事（我们是按这个决定发不发的）：
   ```c
   // 唯一变量: <精确到一行/一个常量>
   // 语义: <为什么输出逐字节不变；若变了，变在哪>
   // 沙箱: python3 -B handoff/ours/04_sandbox/suite.py --kernel <scratch 副本>
   // 判据: 读哪几格 / 多少算赢 / 多少算平 / 多少算输
   ```
4. **不要**在补丁里混进第二件事（重排格式、改注释、顺手改名都算）。
5. 你不确定能不能编译的，就标 `[UNVERIFIED]`，别假装能过。

我们收到后：`git apply --check` → 跑沙箱 → 过一次真机 OUTBIN 对拍 → 才发炮。
**所以补丁能不能 apply，决定它会不会被读第二遍。**
