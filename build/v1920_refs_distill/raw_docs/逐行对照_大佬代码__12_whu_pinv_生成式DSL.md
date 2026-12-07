# 12 · whu / 大爱仙尊 的 pinv：一个"生成式 DSL"

> 读的范围：`pinv_dsl_common.h` 的 1–34 行（`pv_*` 原语层，**全文**）、
> `pinv_dsl_window.h` 的 6–70 行（cube 原语 + `gemm_v0`）与 240–560 行（面板消元主体，**抽样逐行**）。
> 未逐行：`pinv_dsl_window.h` 的另外 ~2400 行、`pinv_dsl_compact.h` 1374 行、`pinv_stable.h` 2034 行。

---

## 1. 第一眼就该看出来的事：这是**生成**的代码，不是手写的

`pinv_dsl_window.h:526-551` 的原文：

```cpp
int32_t selected = ((((chunk / 2) * 64) + pivot) + ((int32_t)(*(uint32_t *)(&(v_)))));
float divisor = pool.GetValue(((((int64_t)vector) + ((int64_t)selected)) - ((int64_t)pivot)));
...
pool.SetValue(((((((int64_t)panel) * (int64_t)64) + ((int64_t)records)) + ((int64_t)pivot)) + (int64_t)16),
              (1.000000e+00f / divisor));
```

**三条证据**：
1. 浮点字面量写成 `1.000000e+00f` —— 这是 `printf("%e")` 的输出格式，人手不会这么写。
2. 变量名带自增后缀：`condval_2`、`chunk_5`、`row_chunk`、`v_` —— 典型的"自动去重命名"。
3. 所有下标都展开成**多层强制转换的整数算术**（`((int64_t)panel) * (int64_t)64 + ...`），
   没有一个人会为了可读性这么写。

★ 结论：**他们的"DSL"= 一层原语库 + 一个代码生成器。**
24 个文件、15000 行，不是 24 份手写代码，而是**一份规格生成出来的多个变体**。

---

## 2. 第一层：`pv_*` 原语（向量侧，26 个）

`pinv_dsl_common.h:10-34` 的全部内容，每个都是**一条指令的包装**，且**签名统一**：

```cpp
// 统一签名：(dst, srcA, srcB, 额外参数...)   —— srcB 在一元运算里占位不用
__aicore__ inline void pv_fill (LocalTensor<float> d, LocalTensor<float>, LocalTensor<float>, float v,int n){Duplicate(d,v,n);}
__aicore__ inline void pv_abs  (LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float>,int n){Abs(d,a,n);}
__aicore__ inline void pv_scale(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float>,float v,int n){Muls(d,a,v,n);}
__aicore__ inline void pv_mul  (LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> b,int n){Mul(d,a,b,n);}
__aicore__ inline void pv_div  (LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> b,int n){Div(d,a,b,n);}
__aicore__ inline void pv_copy (LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float>,int n){DataCopy(d,a,n);}
__aicore__ inline void pv_sqrt (LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float>,int n){Sqrt(d,a,n);}
__aicore__ inline void pv_reduce_max(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> w,int n){ReduceMax(d,a,w,n,false);}
__aicore__ inline void pv_reduce_sum(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> w,int n){ReduceSum(d,a,w,n);}
__aicore__ inline void pv_gather(LocalTensor<float> d,LocalTensor<float> a,LocalTensor<uint32_t> offsets,uint32_t base,int n){Gather(d,a,offsets,base,n);}
```

**统一签名的意义**：生成器只需要知道"这条原语有 4 个槽"，就能把任意表达式树映射成调用序列，
不用为每个算子单独写模板。**这是"能生成"的前提。**

### 2.1 把"掩码"当数据：`pv_max_available` 家族

```cpp
__aicore__ inline void pv_max_available(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float>,
                                        uint32_t bits){ uint64_t mask[2]={bits,0}; WholeReduceMax(d,a,mask,1,1,1,8); }
__aicore__ inline void pv_max_two32(..., uint32_t lo, uint32_t hi){ uint64_t mask[2]={uint64_t(lo)|(uint64_t(hi)<<32),0}; ... }
__aicore__ inline void pv_mask_init (LocalTensor<uint32_t> d, ..., int n){ uint64_t bits = n==64?~0ULL:(1ULL<<n)-1; d.SetValue(0,bits); d.SetValue(1,bits>>32); }
__aicore__ inline void pv_mask_clear(LocalTensor<uint32_t> d, ..., int bit){ d.SetValue(index, d.GetValue(index) & ~(1u<<(bit%32))); }
```

**`pv_mask_clear` 是"已选列集合"的运行时维护**：主元消元时每选一列就把它从候选掩码里清掉，
下一次 `pv_max_available` 自动跳过。
⇒ **主元搜索不用标量循环，用掩码 + `WholeReduceMax`**。这正是 zju 的同一招，但这里被抽象成了原语。

### 2.2 `pv_load_rows` / `pv_store_rows`：把 stride 单位写死

```cpp
DataCopyPad(d,a, DataCopyExtParams{rows, cols*4, sourceGap*4, destinationGap/8, 0},
              DataCopyPadExtParams<float>{padding, 0, uint8_t((8-cols%8)%8), 0});
```

- GM 侧 gap：`×4`（float 字节数）
- UB 侧 gap：`/8`（**32B block**）
- `rightPadding = (8 - cols%8)%8`：自动补齐到 8 的倍数（32B）

★ 这三个单位换算（元素→字节→32B block）是 DataCopyPad 最容易错的地方，
他把它**封在函数里一次写对**，生成器永远不用再碰。

---

## 3. 第二层：cube 原语（`tl::ascend`）

`pinv_dsl_window.h:9-70`：

```cpp
template<class T,unsigned M,unsigned N> void copy_gm_to_l1 (LocalTensor<T> d, GlobalTensor<T> s, unsigned stride, unsigned rows=0, unsigned cols=0);
template<class T,unsigned M,unsigned K> void copy_l1_to_l0a(LocalTensor<T> d, LocalTensor<T> s, unsigned rows, unsigned cols);
template<class T,unsigned K,unsigned N> void copy_l1_to_l0b(LocalTensor<T> d, LocalTensor<T> s, unsigned rows, unsigned cols);
template<class T,class U,unsigned M,unsigned N> void mma(LocalTensor<T> a, LocalTensor<T> b, LocalTensor<U> c, bool init, unsigned k, unsigned char=0);
template<class E,TPosition P> LocalTensor<E> PvCubeL0(TBuf<P>& x);                       // TBuf → L0 视图
template<class E,class V>      LocalTensor<E> PvCubeL0(LocalTensor<V>& x);                // LocalTensor → L0 视图
template<class T,class U,unsigned M,unsigned N,unsigned K,bool TA=false,bool TB=false,class AB,class BB>
void gemm_v0(LocalTensor<T> const& a, LocalTensor<T> const& b, LocalTensor<U> const& c, AB& ab, BB& bb, bool init);
template<class T,class U,class Layout,unsigned M,unsigned N,bool Relu=false>
void copy_l0c_to_gm(GlobalTensor<U> d, LocalTensor<T> s, unsigned stride, unsigned rows=0, unsigned cols=0);
```

**注意 `M/N/K` 是模板参数**：每次 GEMM 的形状在编译期定死，
生成器为每个 shape 组合实例化一份 —— 这就是"过拟合到 shape"的**工程化形态**：
不是人写 62 个分支，而是**生成器按 shape 生成 62 份代码**。

`gemm_v0` 的参数 `TA/TB`（是否转置）、`Relu`（是否带激活）、`AB/BB`（A/B 的缓冲引用）
—— 这四个开关决定了它能在不写循环的情况下表达大部分小 GEMM 形态。

---

## 4. 算法主体：面板消元 + 255 行分块

`pinv_dsl_window.h:502-551` 的核心循环：

```cpp
for (int32_t pivot = 0; pivot < block; ++pivot) {
    int32_t remaining = (size - pivot);
    pv_gather_offsets(pool[vector], pool[0], pool[temporary + 64], (pivot * (pitch + 1)) * 4, remaining);
    ...
    int32_t selected = ((((chunk / 2) * 64) + pivot) + ((int32_t)(*(uint32_t *)(&(v_)))));
    float divisor = pool.GetValue(((int64_t)vector + (int64_t)selected) - (int64_t)pivot);
    if (selected != pivot) {                       // 行交换：只换 permutation，不动数据
        float old = pool.GetValue((int64_t)permutation + (int64_t)pivot);
        pool.SetValue((int64_t)permutation + (int64_t)pivot, pool.GetValue((int64_t)permutation + (int64_t)selected));
        ...
    }
    pool.SetValue((int64_t)panel*64 + (int64_t)records + (int64_t)pivot, pool.GetValue((int64_t)permutation + (int64_t)pivot));
    pool.SetValue((int64_t)panel*64 + (int64_t)records + (int64_t)pivot + 16, (1.000000e+00f / divisor));
    ...
    pool.SetValue((int64_t)vector + (int64_t)selected - (int64_t)pivot, 0.000000e+00f);   // 主元列清零
    for (int32_t chunk_5 = 0; chunk_5 < (((pitch + 63) - ((pivot/8)*8)) / 64); ++chunk_5) {
        for (int32_t row_chunk = 0; ...; ++row_chunk) {
            pv_mad_strided(pool[...], pool[...], pool[...],
                           min((pitch - (pivot/8)*8) - chunk_5*64, 64),
                           min((remaining - row_chunk*255), 255),
                           1, 1, 0, (pitch/8), 0, 1);
        }
    }
}
```

**四个可迁移的设计**：

1. **行交换只改 `permutation` 数组，不搬数据**。
   `pool.SetValue(permutation + pivot, ...)` —— LU 分解的行交换被记成一个置换表，
   最后统一应用一次。**省掉 `n` 次行交换的搬运**。
2. **`1/divisor` 提前算好并和置换记录放在同一块 64 元素区域**
   （`records + pivot` 存置换，`records + pivot + 16` 存倒数）—— **记录与系数同布局**，
   后面按同一套偏移就能同时取到。
3. **行方向按 255 分块**（`min(remaining - row_chunk*255, 255)`）：
   `repeat` 参数是 `uint8`，上限 255。**超过就必须分块**，这是硬件约束不是优化。
4. **`pitch/8` 作为 stride**（单位 32B block）—— 又一次印证 `行距/8` 这个换算
   （与我方 swiglu `R4-K7` 的教训同源，独立出现）。

---

## 5. 这套东西的"真实价值"与"真实代价"

| 维度 | 评价 |
|---|---|
| 可维护性 | **低**：生成代码不可读，改算法必须改生成器 + 重生成 |
| 覆盖率 | **高**：24 个变体覆盖不同 shape 组合，人力写不出这么多 |
| 性能 | 中上：原语是"一条指令一层"，没有多余抽象开销；但没有 `unitFlag`/`havePrev` 那种手写流水 |
| 可移植 | 低：`pool` 全用整数偏移，换 UB 布局要重生成 |
| 学习价值 | **高**：它证明了"生成 60 份代码"比"手写 60 个分支"更现实 |

★ **不该抄的地方**：这套 DSL 是为"一次比赛、固定 shape 集合"做的。
它的 `pool` 偏移全是魔法数，`pinv_stable.h` 2000 行里藏着大量针对具体 n 的常量。
**我方若照抄，会在下一个 shape 上全崩。**

★ **该抄的一点**：**把三件最容易错的事封成函数，只写一次**——
`DataCopyPad` 的三套单位换算、`WholeReduceMax` 的掩码构造、`Gemm` 的 M/N/K 模板实例化。
我方这三件事在每个 kernel 里各写一遍，每次都可能写错。

---

## 6. 与我方 pinv 的对照（补 `09` 的空白）

| 维度 | whu/大爱 | 我方 v189 |
|---|---|---|
| 代码来源 | **生成器产出**（24 变体） | 手写单文件 5089 行 |
| 原语层 | 有：`pv_*` 26 个 + cube 6 个 | 无（直接调 AscendC API） |
| 行交换 | 置换表，最后统一应用 | 逐次搬行 |
| 主元搜索 | 掩码 + `WholeReduceMax` | （v189 已改，见 `09`） |
| 单位换算 | 封在 `pv_load_rows/pv_store_rows` | 每处手写 |
| 编译期 shape | `M/N/K` 模板参数 | `constexpr` 常量 + 少量模板 |
| 可读性 | 极低 | 高 |

**结论**：这是两种极端。
我方用"人的可读性"换"可维护"；他用"生成器的可维护"换"人不可读"。
**在固定 shape 的比赛里，生成式更快；在 shape 会变的赛题里，我方路线更稳。**
选哪条取决于：**你的 shape 集合在什么时候冻结。**
