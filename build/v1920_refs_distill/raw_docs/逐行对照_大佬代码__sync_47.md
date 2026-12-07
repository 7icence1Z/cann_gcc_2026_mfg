# sync_47 — 我方 RLSE 2349 主文件逐行手册增补（来源：47_我方RLSE_2349主文件逐行.md）

## R2 死亡名单新增

- [R2-k47-1] 注释与实现双漂移（SyncAll 版）：RunSplitB 文件头注释宣称"全部核无条件经过 SyncAll 屏障后由 0 号核合并"（kernel L946），实现却是原子 float 计数器最后到达者自合并（L994-1007），且 L1010 自注"BISECT2: 合并回读也禁用"——合并段 L1011-1013 只写自己部分结果、从不读他核槽位，属伪合并。
- [R2-k47-2] 裸块+悬挂 else 语法死结：Process 里 L1487 const 声明后 L1488 是裸 `{`，L1544 for 收尾后 L1545 `} else {`——裸块后接 else 无法编译；work/empty 与 旧副本 两份 1,552 行逐字节一致同构（cat -A 核验），RunCaseB 唯一调用点 L1546 正挂在此 else 中。提交前无编译闸门（同 R2-k46-2 家族）。
- [R2-k47-3] "写了就算实现了"防御函数：tiling EnsureNotScalar（L32-37，0 维→[1]）定义后全文件零调用；kernel BaseOf/OffOf（L269/L282）被里程计取代后同样零调用残留——死函数会误导 audit 结论（audit 指认的 [1] 行为在死代码里，活路径 0 维实走 kernel L1423-1429 兜底）。
- [R2-k47-4] attr 消费链断头：keep_dims 在 tiling L126-130 读取、L139 写进 tiling，但 infershape L29 直接 `*output_shape = *in_shape` 复制输入（keep_dims 未实现，L15 还留着 TODO），kernel 零消费——字段存在 ≠ 语义实现；同族断头字段还有 blockFactor/ubFactor（tiling L142-143，kernel 无此成员）与 coreNum_（kernel L155 读后零用）。
- [R2-k47-5] 死路径若复活即三重雷：RunSplitB 守卫 L1480 `false &&` 恒假，但 ①host workspace 0 字节（tiling L25/L55）vs kernel 写 wsPtr_ 槽位（L986-1002）越界；②原子加后 L1004 立即 GetValue 无 DCCI（DCCI 在 L1008 判定之后）到达判定可能读陈旧值；③合并段是伪合并（R2-k47-1）。

## R4 案例库新增（K233-K240）

- K233 里程计模式：BReset 起点一次除法分解多维坐标，BNext 进位全加/减/比较（kernel L303-355），RunCaseB 再把 b/tk 除法也改每 tile 累加+跨界归零（L1387-1412）——Ascend 标量无硬件除法器的标准替代，全库最干净实现。
- K234 哨兵值 dtype 化：SentValue\<T\> 对 fp16 取 -65504 而非 fp32 的 -3.0e38（kernel L40-48），配 DataCopyPad rightPad 填充 lane（L389/L413）——哨兵照抄 fp32 值会在 half 强转时溢出。
- K235 flat 融合判据：归约轴连续（contigA_）且内层保留维为 1 时 flatA_=true，G 个组视作一条扁平流、"通道宽度不再受 Ck 限制"（L257-259），下游 RunCaseABatched/ABig 的 R 选择直接白吃（L620/L686）——特例识别收敛到 BuildPlan 一处。
- K236 列切核防碎 DMA：PK_>=blockNum_ 时不切列，否则 want=(Ik_*PK_)/cores 上取整到 32B unit（Process L1490-1497），注释带实测"切列把 DMA 连续块切碎，[1024,4096,32] 慢 3.5x"——切核维度不是越多越好，判据要写进代码。
- K237 tile 宽度压 IN_TILE/2 保单趟：RunCaseB 显式把 effTile 钳到 IN_TILE/2（L1371-1376），因为 rowsPer>=2 才能块内单趟，否则落两趟路径访存翻倍——把路径分派条件反喂给切参。
- K238 手工 UB 子分配：一块 bufTMax 内按固定偏移切 4 个临时区 mSlot[1024]/[1088]/[1152]/[1216]（L776-779），省 4 条 InitBuffer，前提容量精算（IN_TILE=2048 刚好装下 1216+64）。
- K239 strided DMA 做跨输出转置：blockCount=64、srcGap=(R_-1)*esz，一次取 64 个输出的第 r 个归约元素（RunCaseAGather L567-596），逐输出循环翻成全宽向量零标量往返——当前死码，复活或移植到其他 reduce 类算子价值最高。
- K240 原子到达计数器替代 SyncAll：SetAtomicAdd\<float\> + 32B DataCopyPad 写 1.0f，最后到达核自认合并者（L994-1007）——思路可复用，但复用前必须补三件事：workspace 字节预算、原子写后读前 DCCI、真合并读他核槽位（R2-k47-5 三雷）。

## R5 触发器新增

- [R5-k47-1] 触发：新增路径函数或改分派树 → 看到零调用函数 → 想到"下一版就是死码化石" → 动作：grep 全部调用点，零调用即删或写明复活条件（本轮 6 条不可达路径 + 2 个死辅助的清理依据）。
- [R5-k47-2] 触发：想临时禁用某路径 → 看到 `false &&` 写法（pinv 46 处 + RLSE L1480 = 全库第 47 处惯例）→ 想到探针忘清率 100% → 动作：提交 diff 里 grep "false &&"，每处必须带解除条件注释，否则按死路径清理。
- [R5-k47-3] 触发：写跨核合并/原子计数 → 看到"最后到达者合并" → 想到 R2-k47-5 三重雷 → 动作：三查 workspace 字节数预算是否为 0、原子写后读之前有无 DCCI、合并段是否真读他核槽位。
- [R5-k47-4] 触发：host attr 进 tiling 结构体 → 看到 keepDims 式"读了写了" → 想到字段存在 ≠ 语义实现 → 动作：顺藤摸到 infershape 是否按 attr 改 shape、kernel 是否真消费该字段（R2-k47-4 断头链清单）。

## R11 分诊表新增

- 症状"reduce 算子输出 shape 错 / keep_dims 不生效" → 命令 `grep -n "output_shape\|GetAttrs" op_host/*infershape* op_host/*tiling*` → 判读 infershape 是否直接 `*output_shape = *in_shape`（infershape L29）、attr 是否写入 tiling 后 kernel 零消费 → 动作：按 reduce 语义重写 infershape（kept 维保留/归约维置 1），再补 kernel 消费。
- 症状"提交编译报 dangling else / 提交前最后一步" → 命令 `grep -n "^\s*{\s*$" kernel文件` 后人工配平 + 最小编译验证 → 判读裸块（L1488）后接 `} else {`（L1545）即死结 → 动作：补 if 头或删裸块，接回时注意 else 里的 RunCaseB 会改变死路径名单。
- 症状"标量循环慢、profile 标量占比异常" → 命令 `grep -n "% \|/ " 内层循环` 查 int64 除法 → 判读是否 BaseOf/OffOf 式逐次除法残留 → 动作：换里程计 K233（BReset/BNext 协议），b/tk 同步改累加（L1387-1412）。
- 症状"跨核合并结果只有部分数据 / 疑似少核贡献" → 命令 `grep -n "wsPtr_\|SetAtomicAdd\|GetValue" 合并函数` → 判读 RunSplitB 家族三雷（R2-k47-5）：ws 预算 0、读前无 DCCI、伪合并 → 动作：先修三雷再谈启用，或直接换 K240 全套。
