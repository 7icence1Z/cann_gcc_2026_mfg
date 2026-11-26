"""v819-nostore-probe —— 仪器探针：故意不落盘（要 µs，不要 Pass）

唯一变量（相对 v817-f2i）：cells 臂最后一批、`count==0`、纯前缀行里，把
`DataCopyPad(g0)` / `DataCopyPad(g1)` / `SetFlag+WaitFlag<MTE3_V>` **整段删掉**，
其余（前缀探测、`Duplicate`/`Cast` 向量修正、`counts[p]=nacc`、`pending`）一字不动。
⇒ 输出必然 WA（命中槽没人写），这是**故意的**：本包只买两个数：
  ① v819 − v817 = 每查询一次 UB→GM `DataCopyPad` + `MTE3_V` 同步的实价；
  ② v819 − v810 = 「40 次标量 GM 存」的实价 − 「向量修正」的实价。
用法：python -X utf8 -B build/cloud24_mk819.py

## 落盘指纹

- 血统：`v735-qcells-ncby-n`
- 本包内核 md5 `8D64AD1A927D86E5292AAF78E0579509`，164658 B（+3922 B，**UB 末端 182272 不变**）
- 生成：`build/cloud24_mk817.py`；**未发**。
