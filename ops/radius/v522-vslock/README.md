# v522-vslock —— 稠密网格臂里那次全排空，每块每查询都在付

血统 v511-f2cast。唯一变量 = `RadiusGridScan` 内层 `PipeBarrier<PIPE_ALL>()` → `SetFlag<V_S>` / `WaitFlag<V_S>`。
