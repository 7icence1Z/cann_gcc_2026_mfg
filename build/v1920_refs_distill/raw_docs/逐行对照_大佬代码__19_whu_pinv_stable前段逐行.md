# 19 · whu `pinv_stable.h` 前段逐行（6–206）：精度兜底引擎 + 跨核主元 + 银行组感知

> 本轮**逐行**读完 6–206 行（类布局 / 同步原语 / `AccurateFull` / `GlobalPivot` / `InstallRefinePacking` 开头）。
> 剩余 ~1830 行未读（主迭代循环），队列在 00 台账。

---

## 一、实现方式

```
StablePinv<WAVE, LOCAL, GROUP>
 ├─ 成员：8 个 calc 平面 + batchU/V/H/L + tileHigh/tileLow（双 float 高低位）+ lowMatrix
 ├─ 同步原语：VS()/SV()/Load/Store 全部是【立即成对】定向屏障，事件 ID 恒 0
 ├─ 行存储二选一：t.local ? UB 常驻(DataCopy+PIPE_V) : GM 工作区(Load/Store)
 ├─ AccurateFull：全 double-float 的 Gauss-Jordan 求逆（精度兜底路径）
 └─ GlobalPivot：跨核主元选择（WholeReduceMax + 字节掩码）
```

---

## 二、好在哪里（5 条）

1. **2 的幂缩放保精度**（`AccurateFull :73-85`）：
   `while (power*0.5 >= scale) power *= 0.5f` 把输入按 2 的幂**缩小**（fp32 下精确、无舍入），
   Gram 矩阵全部在安全域内算完，最后 `/power` 还原。
   ★ 这比"逐项 clamp"干净：**2 的幂缩放不引入任何舍入误差**。
2. **`Wide{h,l}` 双 float 全程手算**（`:89-117`）：点积用
   `Plus(sum, Times({x,0},{y,0}))` 逐元素 Dekker 展开——
   **整个 Gauss-Jordan 的消元、主元交换、除法全部在双精度域**。
   这是"数值兜底路径"的极限形态：慢，但任何病态矩阵都不崩。
3. **跨核主元用字节掩码打包**（`GlobalPivot :146-158`）：
   `active[2] = {0x0101010101010101ULL, 0}` ——8 个核的结果各占 1 字节，
   `WholeReduceMax(red, gather, active, groups, ...)` 一次归约 8 组；
   尾组用 `active[0] &= (1<<(tail*8))-1` 掐掉。**掩码按字节打包进 uint64**，
   一次 reduce 替掉 `cores` 次标量比较；`red.GetValue(i*2+1)` 直接给出索引。
4. **UB 银行组感知的 scratch 打包**（`InstallRefinePacking :202-206`）：
   `tileHigh.GetPhyAddr()>>5 & 15` vs `tileLow` —— 检查两个张量是否落进**同一个 bankgroup**，
   是的话把 span 从 `candidate*r8` 换成 `span+64` 拆开。
   ★ 这是 R4-D5（bankgroup 冲突）的**分配器级应用**：不只是加 padding，是动态搜索不冲突的排布。
5. **行存储 UB/GM 二选一**（`ReadRow/SaveRow :44-51`）：`t.local` 编译期或 tiling 决定行驻留 UB 还是
   GM 工作区——**同一套算法两档内存策略**，由数据规模决定。

---

## 三、不容易想到的

1. **全文件只用事件 ID 0**：因为整段是**单流水顺序代码**（标量主导），
   立即成对屏障（`SetFlag;WaitFlag` 相邻）天然正确——**与我方"立即成对=定向屏障，安全"的判据一致**，
   但这里做到了极致：**同一个 ID 复用到所有管道对**也没问题，因为从无并发在飞。
2. **`Dot` 的双路归约**（`:52-57`）：`r8<=64` 用 `WholeReduceSum`，否则 `ReduceSum`——
   **按宽度选归约指令**，避免 ReduceSum 在短向量上的浪费。
3. **`Load` 里 `MTE2_V` 和 `MTE2_S` 都等**（`:24-25`）：一次搬运之后既可能有向量读也可能有标量读，
   两个事件都成对等——**为"两种消费者"各付一道栅栏**，比猜谁先读安全。
4. **`Root` 用向量开方算标量**（`:68-70`）：`red.SetValue(0,value); SV(); Sqrt(red,red,1); VS()`——
   标量开方没有专用指令，**借 1 元素向量管道**完成（与 shu 的标量借 Exp 同思路）。

---

## 四、容易想错的

| 陷阱 | 正解 |
|---|---|
| 病态矩阵直接上 fp32 | **先按 2 的幂缩放**（精确无舍入），算完除回去 |
| 跨核 max 用标量循环比 | **字节掩码打包 + 一次 `WholeReduceMax`**，索引从结果的低半字拿 |
| scratch 布局只看总大小 | **要看 bankgroup**：两个热张量同组就错开 64 元素 |
| 屏障 ID 要全库唯一 | **单流水顺序代码里恒用 ID0 的立即成对即可**；"唯一 ID"是并发在飞时才需要 |
| 标量开方用 `sqrtf` | 借 1 元素向量 `Sqrt`（有些平台标量库没有/更慢） |
| 行存 GM 或 UB 二选一定死 | 用 `t.local` 做成**两档**，按规模路由 |

---

## 五、剩余（下一轮）

`:206-2034` 的主迭代循环（WAVE/LOCAL/GROUP 三开关下的批量消元与精化）未读。
`InstallRefinePacking` 的后半段已经露出"12 个 slot 跨 3 区域"的批量精化结构，
是"补偿更新每次调用摊平"（pinv v189 的 per-call 结论）的配套实现。
