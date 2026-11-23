# v654-novpipe

**血统**：v648-finegate（md5 `3C07DBB271F83C47E8C01EF950782F44`，纪录 32.61）⇒ 本包 md5 `98D99D923606733329603A1DEC8E1169`。
**唯一变量**：删掉 `CompareScalar` 之后那一次冗余 `PipeBarrier<PIPE_V>()`（dig-compact C1）
**判题机读数**：未发（无 sid）

## 判据与结论
**读数未知**：同 v651（429 + 重试中断）。删除型改动、体积 −? B，随时可再发。

## 与已闭线的关系
本包不重开 §0.5 的任何一条（造表向量化 / blockDim / 屏障族 / 写端攒批 / FMA / fp16 打包 / 块级 AABB / 一维 F2 桶 / 标量 qgrid）。
