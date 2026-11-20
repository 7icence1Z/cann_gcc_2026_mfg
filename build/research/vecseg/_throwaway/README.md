# 非交付物

`_patch*.py` = 编辑 `xcheck.py` 用的一次性改写脚本（改完即弃，留档只为可复现改写过程）。
`_diag*.py` = 三次定位假失败的临时诊断（`_diag_xc.py` 找出"单批窗给成 (0,n)"，
`_diag_f16.py` 找出"参考的命中表被 k 截断"，`_diag_ref*.py` 用来反证参考里
`wrap-nextstart` 格的框架不是"从 px[b+1] 起"）。

**这些文件不参与任何设计结论，也不要提交。** 真正的交付物在上一级目录：
`DESIGN.md` / `SHIM.md` / `vecseg_core.h` / `vecseg_sim_driver.cpp` / `xcheck.py` / `plan_report.py`。
