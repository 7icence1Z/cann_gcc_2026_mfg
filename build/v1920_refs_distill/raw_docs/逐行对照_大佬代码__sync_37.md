# sync_37 · 37 号文档（fire 四队 ceprei/GDUT/xjtu/NJPJI 逐行）手册增补

> 依据：37_fire_ceprei_GDUT_xjtu_NJPJI逐行.md。行号指各队 op_kernel/fire_candidate_decode_fusion.cpp（另注明者除外）。本文件只增补，不改 playbook 原文。

## R2 死亡名单新增

- R2-37a【事件 ID 跨 pipe 并发挂死】ceprei L37-42/L752-757：不同 pipe（S_V 与 MTE2_V）对用同一事件 ID 并发，若硬件事件 ID 全局共享会冲掉 pending flag、WaitFlag 永远等不到、内核挂死；本地验不了就不做（ceprei 因此撤掉"建表挪 Process"方案，宁放弃 0.3μs）。
- R2-37b【Reciprocal 近似误差】NJPJI L14/L208：sigmoid 用 Reciprocal 误差约 1e-3，判分对精度敏感场景必须 Exp+精确 Div。
- R2-37c【FP16 Cast 原地覆盖源】GDUT L519-521：Cast(half, float) 逐元素推进时目标区会踩到未读源区，必须另开 half 区（偏移 MAX_TILE*5*2），不能同址。
- R2-37d【TQue 深度模板参数≠InitBuffer num】GDUT L59-65：单 tile 时正常、双 tile 时 AllocTensor 永久自旋、stream 不返回（表现为 kernel 超时），无显式报错，现场极难诊断。
- R2-37e【tiling 位域手工 ABI】xjtu L113-140：Host 把 tiling 压进一个 uint64、kernel 按位域解出（batch 3bit/units 13bit/extra 6bit/blocks 6bit），改 host 位域不改 kernel 即静默错位，无任何编译期保护。
- R2-37f【表长按 MAX_ROWS 建】ceprei L676-678：v8 按 MAX_ROWS(224) 建表使小档 4.46→30.89μs；表长必须按 tileRows_，且 2786 次标量写差 26.76μs ⇒ SetValue 单价约 9.6ns。

## R4 案例库新增（K153-K160）

- K153【哑车道常量夹带失效】ceprei L264-275：想让 idxG 哑车道取 -0.5"负半区"随 Mul 乘掉，实际 lane0/1 取的是 gx/gy 从头没被减到，离线复刻报 x/y 整体偏大 0.5·s；正确做法是哑车道指零区 + 显式 Adds(g,g,-0.5) 再 Mul 折回（L271-274）。光读代码看不出来，必须离线复刻。
- K154【"合并 item 降固定开销"证伪】ceprei L128-136：v13 让一个 item 覆盖 bp_ 个 batch，模型预测 17.7→7.7μs，实测 17.25μs（中档 +33%）——"每 item 1.23μs 固定开销"是过拟合模型，减 item 数同时把每 item 元素量乘了 3 倍。
- K155【"多开 item 就能流水"证伪】ceprei tiling.h L94-107：FIRE_MAX_TILE_ROWS 832→416 上机 fp32 大档 25.12→26.04、fp16 24.31→27.33 净亏回退；增量与行块无关 ⇒ 成本在每 tile 固定量（展布 Gather+搬运事务），且"DB 未生效"的另一种成因是没有第二个 item 可用（L66-69）。
- K156【运行期 count 内联爆炸】GDUT L262-267：把 11 次 ArithProgression 的 count 改运行期变量，编译器为每次调用内联完整分块循环，目标文件 +26% 且 Init 更慢；正解是一次 ArithProgression 基表 + 11 次 Muls/Adds 仿射（L279-289）。
- K157【pack 表 magic multiply】GDUT L229-255：tab[k]=(k%5)*PLANE+k/5 用 3277/2^14 乘加移位（k<2560 逐值验证无误差）+ 恒等式 PLANE*k-(5*PLANE-1)*q 实现，7 条向量指令取代 2560 次标量 SetValue（实测约 20μs）；标量写表后须 PipeBarrier<PIPE_ALL> 才能被向量 Gather 读（L254），向量写表则不用。
- K158【标量/向量 pack 盈亏平衡】GDUT L289-309：向量建表约 1230 cycle vs 标量 pack 14 cycle/对，交点约 18 个候选；每核候选数 >=16 才启用 Gather pack，pad 实例用编译期常量表达（blockFactor>=512 ⇒ 每核 >=465）。优化必须带门槛。
- K159【过度屏障是性能税】NJPJI L118-152/L201-234：每条向量指令后跟 PIPE_V、每阶段 PIPE_ALL，vs ceprei v21 连 GatherPriors 末尾的 PIPE_V 都删了（ceprei L835-839：Gather 是硬件 vgather、同 PIPE_V 按序发射，跨 pipe 才需要屏障）。屏障规则：向量链内不需要、跨 pipe 才需要（NJPJI L15 的规则本身正确但执行过度）。
- K160【常量巧合复用埋雷】NJPJI L45/L190-191：输出 GM 尺寸复用 PLANE_PR(=5)，恰与输出 5 字段相等才正确；复用语义无关常量使"改输出字段数"变成隐式陷阱。

## R5 触发器新增

- R5-37a：榜单差距拆成绝对值后小/中档几乎相同而总时间差数倍 ⇒ 存在与 shape 无关的每核固定成本，先查建表/流水空转/核数，不查算力量（ceprei L18-26）。
- R5-37b：fp16 比 fp32 同 shape 慢一倍以上 ⇒ 查向量车道数（哑车道）与中间缓冲 dtype 覆盖字节数，rank1 两 dtype 逐点几乎相同是标杆证据（ceprei tiling.h L31-53、cpp L223-230）。
- R5-37c：小 shape 慢、大 shape 正常 ⇒ 查表/缓冲是否按 MAX 常量而非运行期 tileRows 建（ceprei L676-678）。
- R5-37d：平面 pitch 是 2 的幂且多平面共存 ⇒ 查 UB bank 同余冲突，非 2 幂 pitch（如 512→520 float）是最便宜解法（GDUT L26-38）。
- R5-37e：向量 API 的 count 从编译期常量改成运行期变量后目标文件变大 ⇒ 查内联膨胀，改用基表+仿射变换（GDUT L262-267）。
- R5-37f：某分支"零收益但零风险" ⇒ 先确认该路径会被走到（ceprei v16 小档判据 tileRows<=48 而判分点 N>=4096，整段是死代码，L48-52）。
- R5-37g：同一档内 B 几乎不影响用时且 dtype 也不影响 ⇒ 瓶颈是每核一次/每 priors 行一次的固定量（建表、展布），不在 item 循环（ceprei L57-63）。

## R11 分诊表新增

- R11-37a【挂死/超时无报错】→ 先查 TQue 深度与 InitBuffer num 是否一致（GDUT L59-65），再查跨 pipe 事件 ID 复用（ceprei L37-42）。
- R11-37b【x/y 整体偏大 0.5·stride】→ 哑车道常量夹带失效，检查展布链里 -0.5 是否真的作用到目标 lane（K153，ceprei L264-275）。
- R11-37c【中档比大档按行归一后更慢】→ 每 tile 固定量（展布 Gather+搬运事务数），不是流水不足；用"拆 tile 反而变慢"的 A/B 证伪（K155）。
- R11-37d【fp16 输出错误/踩内存】→ Cast 是否原地（R2-37c，GDUT L519）。
- R11-37e【sigmoid 精度差约 1e-3】→ Reciprocal 换 Exp+精确 Div（R2-37b，NJPJI L208）。
- R11-37f【fp32 与 fp16 同速是健康标志】→ 若两 dtype 明显不同速，说明向量覆盖字节数随 dtype 变化，行宽没统一到真字段数（ceprei tiling.h L31-40）。
