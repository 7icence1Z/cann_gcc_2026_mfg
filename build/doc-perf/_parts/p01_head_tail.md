## 3.8.3 头尾开销优化（分类页）

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/overhead_optimization.html

【官方原文】
> 头尾开销优化
>
> - 设置合适的核数和算子Kernel类型
> - 限制TilingData结构大小
> - 避免TPipe在对象内创建和初始化
> - 核函数内删除Workspace相关冗余操作
> - 设置DCI编译选项来减少算子尾开销

【原文位置】页面正文（本子树唯一内容即该 5 条目录）

【它说了什么】这一分类下官方共给出 5 条降低头尾开销的建议。

---

## 设置合适的核数和算子核函数（Kernel）类型

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html

【官方原文】
> 在算子执行过程中，可能会因为以下几个原因产生额外的启动开销或者头开销：
>
> 1.  **核启动**：每个核在启动时需要进行初始化操作，加载必要的配置和资源。
> 2.  **核取址TLB MISS**：当核在访问内存时，如果Translation Lookaside Buffer（TLB）中没有对应的页表项，就需要从内存中加载页表项，这会导致额外的延迟。
> 3.  **同地址访问冲突**：由于硬件限制，多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延。
> 4.  **变量资源初始化**：在算子执行前，需要初始化一些变量和资源，这也可能带来额外的性能开销。
>
> 头开销会随着使用的核数增加而增加。下图展示了这部分头开销随启动核数的变化情况。
>
> **图1** 头开销随启动核数的变化
> ![](/assets/header_cost.DiCD0ZZU.png "头开销随启动核数的变化")
>
> **对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升。**这种优化方式的本质是在头开销耗时和单核计算量耗时之间进行权衡。为了达到最佳性能，开发者需要通过实践尝试，找到最合适的核数设置。
>
> - 对于自定义算子工程，可以在TilingFunc（算子工程提供的在Host侧计算Tiling的默认函数）中通过SetSimdNumBlocks接口来设置算子使用的核数，具体设置方法请参考SetSimdNumBlocks；对于核函数（Kernel）直调工程，可以在<<<>>>调用时指定算子使用的核数。
>
> - 此外，算子的核函数（Kernel）类型也会影响算子启动的核数。以纯Vector算子为例，如果以混合启动的方式执行该算子，调度器会同时启动Vector核和Cube核。然而，此时Cube核并没有实际的计算指令，但仍会产生核启动和核初始化的头开销。因此，建议设置合适的核函数（Kernel）类型以最小化头开销。
>
>   通常，算子工程会通过算子使用的指令自动识别算子类型，但该功能无法区分AIC和AIV的配比，默认按照AIC:AIV为1:2的配比下发任务。此外，自动识别功能可能失效，因为其依赖于编译优化的结果。所以推荐用户手动设置算子的核函数（Kernel）类型。具体设置方法请参考[设置核函数（Kernel）类型](../../../../api/SIMD-API/basic_api/tool_interface/execution_mode/set_Kernel_type.html)。

【原文位置】第 1 节（四条头开销来源，编号列表 1–4）；第 2 节（图1 + 加粗结论段）；第 3 节（两个 `-` 列表项）

【它说了什么】该页把算子启动的额外开销列成四类来源（其中第 3 条即"同地址访问冲突"），给出"头开销随启动核数增加而增加"的定性结论，并对微秒级算子给出"减少启动核数、增加单核计算量"的写法建议，同时要求手动指定 Kernel 类型以免 Cube 核空启动。

> **★ 特别提醒 (a)：µs 级算子的官方写法建议 —— 原文已在上面加粗，逐字为：**
>
> **对于整体耗时在微秒级别且单核计算量耗时较少的算子，可以通过减少启动核数并增加单核计算量的方式来获得性能提升。**
>
> 出处同页（core_count_kernel_type.html）。原文只给方向（减少核数 / 增加单核计算量 / "通过实践尝试找到最合适的核数设置"），**未给任何量化比例或具体核数**。

> **★ 特别提醒 (b)：所有核在入口读同一份数据（同地址访问冲突）—— 官方的描述在第 1 节第 3 条，原文逐字为：**
>
> **同地址访问冲突**：由于硬件限制，多个核同时访问相同的内存地址时可能会发生冲突，导致额外的时延。
>
> 出处同页（core_count_kernel_type.html）。**该条只是"头开销来源"清单中的一条，本页没有展开任何规避写法**；规避写法在另一页
> `memory_access/avoid_same_address_access.html`（见下文该页摘录）。

---

## 限制TilingData结构大小

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html

【官方原文】
> 【优先级】中
>
> 【描述】TilingData结构是Tiling切分信息的载体，当Host侧按照Tiling切分策略计算完Tiling后，算子会以入参的方式将Tiling切分信息从Host侧传递到Device侧，此时Tiling信息存放在GM上。调用GET_TILING_DATA宏后，会将Tiling信息从GM拷贝到AI处理器的栈空间上，期间会有拷贝开销，由于GM访问效率较低，同时考虑到栈空间限制，需要限制TilingData结构大小。拷贝耗时为us级别，在小shape的场景下，进行此类优化收益会更加明显。
>
> 限制TilingData结构大小，可以从以下方面考虑：
>
> - 减少不必要的TilingData结构变量；
> - 根据Tiling的数据范围选择合适的变量类型；
> - 合理排布TilingData结构；
> - TilingData整体结构要求8字节补齐。

【原文位置】页面开头"【描述】"段 + 其后的 4 条 `-` 列表

【它说了什么】TilingData 由 GM 拷到栈空间会产生拷贝开销，官方称该拷贝"耗时为us级别"，并称小 shape 下这项优化收益更明显；减小结构体有 4 个方向（减变量、缩类型、调排布、8 字节补齐）。

【官方原文】（反例，字段类型过大 / 字段冗余）
> 【反例】
>
> - 如下的示例中存在TilingData结构变量冗余的情况：NumBlocks信息已经通过SetSimdNumBlocks接口进行设置，可以在核函数（Kernel）侧调用GetBlockNum接口获取，无需通过TilingData结构传递。
> - 此外，变量的数据类型也不合理：formerNum和tailNum分别为计算整块数据的核数和计算尾块数据的核数，不会超过NUM_BLOCKS的值，使用uint8_t类型即可；formerLength等变量根据其计算逻辑，不会超出uint32_t的范围，使用uint32_t类型即可。

【原文位置】"【反例】"小节

【它说了什么】官方明确"核数不必走 TilingData 传，Kernel 侧用 `GetBlockNum` 取"，并给出 uint8_t / uint32_t 的类型收缩示例。

【官方原文】（8 字节对齐的字节数后果）
> 【反例】
>
> 如下的示例中TilingData结构不合理：由于AI处理器访存需要8字节对齐，在用户定义TilingData结构后，Ascend C工程框架会按照8字节对齐的方式对字节进行补齐，并保证整体TilingData结构满足8字节对齐要求。如下TilingData结构formerNum和tailNum变量都会补充3个字节，整体TilingData结构会因为8字节对齐再补充4个字节，该TilingData结构共计补充**10**个字节。
>
> 【正例】
>
> 如下的示例中，对Tiling参数的排布进行了调整，字节排布合理，只需要补充**2**个字节，达到了减小TilingData结构的目的。

【原文位置】页面末尾两组"【反例】/【正例】"（8 字节对齐）

【它说了什么】同一组字段只改排布，框架补齐的字节数从 10 B 降到 2 B（原文自报数字，非本文推算）。

---

## 避免TPipe在对象内创建和初始化

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/avoid_tpipe_init_in_object.html

【官方原文】
> 【优先级】中
>
> 【编译器背景知识】创建类对象时，会分配内存空间，用于存储类中的相关成员变量或函数。当类中变量需要参与计算时，变量值从内存被加载到寄存器，计算完成后，变量从寄存器存储回内存。Scalar常量折叠和常量传播是编译器编译时的优化方式，优化前编译器会判断变量是否只初始化过一次或只赋值过一次，若满足此编译优化的前提条件，变量值将会尽量驻留在寄存器中，从而在后续使用变量时，将减少读取内存的操作，提升运行性能。
>
> 【描述】TPipe是用来管理全局内存和同步的框架，用户可以调用TPipe的接口，为TQue/TBuf进行内存分配。在编写Ascend C算子过程中，经常用一个类存放计算所需的相关变量，这里称类名为KernelExample。当TPipe对象在KernelExample类的实现中定义并初始化时，TPipe对象的内存空间在整个KernelExample对象的内存空间之中；需要注意的是，创建TPipe对象时，对象初始化会设置全局变量的TPipe指针，这导致KernelExample对象的内存有被外部污染的风险，此时编译器的编译优化将采取保守策略，不会对KernelExample对象中的Scalar变量进行常量折叠和常量传播。因此，在任何场景下，我们都建议将TPipe对象创建于KernelExample类外部，使得TPipe对象的内存空间独立于KernelExample类对象的内存空间，触发编译器对KernelExample类内Scalar的编译优化，减少算子Scalar指令耗时。

【原文位置】"【优先级】"行、"【编译器背景知识】"段、"【描述】"段

【它说了什么】TPipe 放在算子类内部会让编译器放弃对该类 Scalar 变量的常量折叠/传播，官方建议"在任何场景下"把 TPipe 建在 KernelExample 类外部，以减少 Scalar 指令耗时。

【官方原文】（性能对比）
> 【性能对比】
>
> **图1** aiv_scalar_time优化前后对比
> ![](/assets/aiv_time.uQwu_-nY.png "aiv_scalar_time优化前后对比")
>
> **图2** aiv_scalar_ratio优化前后对比
> ![](/assets/aiv_ratio.B4piXX6l.png "aiv_scalar_ratio优化前后对比")
>
> 通过性能数据对比可以看出，Scalar优化效果显著，平均时间从281us减少到236us，下降17%；平均scalar_time时延占比从21%下降到17%。因此在Scalar bound（达到上限）的场景下可以使用此优化措施。

【原文位置】"【性能对比】"小节（两张图 + 一段结论）

【它说了什么】官方自报：该改造后平均耗时 281 µs → 236 µs（原文称"下降17%"），scalar_time 占比 21% → 17%（数字全部为原文抄录，本文未复算）。

---

## 核函数（Kernel）内删除Workspace相关冗余操作

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/remove_workspace_redundancy.html

【官方原文】
> 【优先级】中
>
> 【描述】在Ascend C算子工程中，编写核函数（Kernel）时传入的参数workspace已经直接赋值为用户Workspace，因此无需再通过SetSysWorkspace和GetUserWorkspace来设置和获取Workspace。减少这些冗余判断后，编译器可以在不使用该参数的情况下进一步优化未用到的workspace变量。

【原文位置】"【描述】"段

【它说了什么】算子工程里 Kernel 入参 `workspace` 已是用户 Workspace，不必再判空、不必再 `SetSysWorkspace`/`GetUserWorkspace`；删掉后编译器可进一步优化。

【官方原文】（反例代码中与本条对应的 7 行）
> ```cpp
>     // 反例，冗余判断
>     if (workspace == nullptr) {
>         return;
>     }
>     SetSysWorkspace(workspace);
>     __gm__ uint8_t* userWS = GetUserWorkspace(workspace);
>     if (userWS == nullptr) {
>         return;
>     }
> ```

【原文位置】"【反例】"代码块开头

【它说了什么】给出被官方点名删除的具体 7 行冗余代码。

---

## 设置DCI编译选项来减少算子尾开销

URL: https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/dci_compile_option.html

【官方原文】
> 说明 该性能优化建议适用于如下型号：
>
> - Ascend 950PR&950DT系列产品
>
> 【优先级】高
>
> 【描述】算子执行结束时，需要将DCache置为无效，防止后续算子继续使用DCache中的数据而受到影响。可以通过在编译选项中添加--cce-no-dcache-flush，用于在算子尾部增加DCI（DataCacheInvalid）指令来使DCache失效。如果不开启该选项，则会默认增加DCCI（DataCacheCleanAndInvalid）指令来使DCache失效。
>
> 插入DCI指令相比于插入DCCI指令，其减少了数据从DCache同步到GM（Clean）的过程，性能上会有一定优势。插入DCCI是一种额外的容错保证，如果开发者使用了\* \_\_gm\_\_的方式改写GM内存，或者调用GlobalTensor.SetValue函数时，没有正确的调用DataCacheCleanAndInvalid接口来保证Cache一致性，编译框架自动插入DCCI恰好可以保证算子精度正常。
>
> 所以在如下场景，可以通过开启该编译选项来降低算子尾部开销：
>
> - 算子使用\* \_\_gm\_\_的方式改写GM内存，或者调用GlobalTensor.SetValue函数时，正确的使用DataCacheCleanAndInvalid接口，手动将数据从DCache中回刷到GM上，保证Cache的一致性。不依赖编译框架自动插入DCCI指令来保证一致性。
> - 算子不包含使用\* \_\_gm\_\_的方式改写GM内存，或者调用GlobalTensor.SetValue函数的代码。

【原文位置】页首"说明"框（型号限定）、"【优先级】"行、"【描述】"段、"所以"引导的两个 `-` 列表项

【它说了什么】在 Ascend 950PR&950DT 上可用 `--cce-no-dcache-flush` 把尾部的 DCCI 换成 DCI，省掉 DCache→GM 的 Clean 过程；前提是算子自己已保证 DCache 一致性。

> ⚠️ **适用性注意（本仓事实，不是文档内容）**：该页在页首"说明"框内把适用范围限定为 **Ascend 950PR&950DT 系列产品**。判题机是 910B3 类（见 `AGENTS.md` §0.0"千域云 910B2 / 判题机 910B3 类"），本页未声明 910B 适用。
