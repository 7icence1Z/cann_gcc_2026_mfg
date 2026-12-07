# 26 · beizhi pinv 剩余策略家族逐行（状态基类 / scalar / jacobi 补遗 / parallel_inverse / deferred256 / inverse199 头 / common / io）

> 基目录：`官方参考/elec-ops-inspection/2026_elec_operator_competition/preliminary/submissioins/beizhi/code/pinv/op_kernel/`
> 共读 16 文件约 3641 行。k21 已读 tiny / jacobi_impl1 / inverse199_impl1（见 21 号文档），本文档读剩余全部。
>
> **先纠正一个直觉**：这批文件的 `impl1/impl2` 后缀**不是两份策略变体**，而是生成器把同一个类模板的成员函数按声明顺序**物理劈成两个文件**（如 state impl1 收 Fence..SharedInverseBlock6，impl2 收 Block7..AssessBatch，恰好按类内声明次序切开，state.h:153-155 两个 include 连续）。真正的"同一策略两份生成变体"在**类级别**：`PinvDeferred256` 与 `ParallelInverse` 同为 `private PinvInverseState<T,N,true>` 的子类、消元主循环几乎同构（deferred256:177-196 RunBlock10 ↔ parallel_impl2:67-96 RunBlock70），差异只在 refine 侧——deferred 版把 RefineInverse 换成打标（deferred256:21-25），parallel 版用 cube 单元真算（parallel_impl1:112-155）；且 deferred 的 N==256 路径整体下沉为 `__ubuf__` 裸内建函数（inverse199.h:87-252），parallel 走 LocalTensor 抽象层。**这对差异才是本文档的灵魂**。

---

## 一、实现方式

### 1.1 状态基类家族：PinvInverseState<T,N,StaticShape>（155+436+459 行）——全部策略的公共底座

```
PinvInverseState<T,N,StaticShape>   纯 protected 成员类（无 public），子类全部 private 继承
 ├─ 数据成员（state.h:20-27）
 │   t(tiling) input/output(GM) exchange/iall/state(GM ws 三视图) :20-22
 │   mat rm piv tmp panel red broad invs(UB float 槽) idx perm ofs(UB u32) raw(T 槽) :23-25
 │   part groupid first ld cols panelCols outputReady :26-27
 ├─ 跨核标量原语（impl1）
 │   Fence()=PIPE_ALL :18-21   Sync()=Fence+SyncAll+Fence（group·groups>1 才 SyncAll）:23-29
 │   Store(dst,a,b,c) 标量走 red 槽 S_MTE3→DataCopy8→MTE3_S :31-40
 │   Load(src) DataCopy8→MTE2_S :42-47
 │   Sum(dst,src) 64 段整归约+尾段，两级 WholeReduceSum :49-61
 │   Dot(x)=Mul+Sum :63-71
 │   Pivot() :73-107  ← 两形态：N==256 直接 64×4 段 reduce；否则 SetMaskCount+COUNTER(0,p)
 │       都走 GetReduceMaxMinCount + union IndexBits 位重解释回下标 :78-88/94-106
 │   NormRoot(z) 标量 sqrt 走向量管道（S_V→Sqrt→V_S）:109-117
 ├─ 行/列装载原语
 │   PowerRowBlock59 :119-150  fp32 直读或步距读+Gather 转置；bf16 先 Cast 再 Gather
 │   PowerRow :152-173  inverse=true 时从 iall 取逆行（步距 DataCopyPad+Gather）
 │   Update(c0,c1,row) :175-195  ← N==256 四象限 MulAddDst {1,1,0,33,0,1} :186-189
 │       否则 UpdateGeneric 64 段循环 :295-303（impl2）
 │   PreparePivot(col,j,pc,row,bad) :393-409  ← 主元 <1e-20f 置 bad 并以 1.0 顶替 :398-401
 │       piv 绑到 panel 列、row/invs 记录、idx[row]=0 :403-407
 │   RestoreOwnerRows(pc,cnt) :411-421  Adds 复制面板 + 对角位补 1.0
 │   LoadBatchColumns(base,ac) :423-439  零填充→列装载→idx/ofs 倍增表→逐列 Gather
 ├─ 幂迭代谱范数：PowerNorm(batch,inverse) :229-260
 │     StaticShape 强制 t.p=N :231-234；每核 rows=(p+group·8−1)/(group·8)·8 :236
 │     测试向量 x[j]=(j·17+13)%31−15 :242（伪随机，手写标量循环）
 │     cache/cacheT 行列双缓存 :238、PowerRow 正/转置各一遍 :247-250
 │     4 轮 PowerMultiply 交替 x→y→x :255-258（PowerMultiply 本体 :197-226，
 │       每轮结果经 exchange GM 跨核汇合 :210-216）
 ├─ refine 共享体（impl1）
 │   SharedInverseBlock1 :266-303  chunk 循环+kc 4 路 acc（acc/acc1/acc2/acc3）MulAddDst 解依赖
 │       段内 r+=64 掩码循环、块间 j+=4 :276-300，MTE2_V / V_MTE2 闸 :274/301
 │   SharedInverseBlock2 :308-337 纯 4 路循环；Block3 :342-363 pp≤256 走 Block2 否则 2 路
 │   SharedInverseBlock4 :369-382  inv 列装载+Brcb+Block3
 │   SharedInverseBlock5 :388-425  8 列分核 refine 主体+Add 树合并+输出（fp32 Gather 重排 / bf16 存 corrected）
 │   BuildResidualBlock :236-258  inv 列 Gather 转置作 coeff→Block1 算 inv·A→取负→对角+1
 ├─ 判定与收尾（impl2）
 │   InitShape :161-178  StaticShape&&N>0 强填 m/n/p/q/pp :164-171；ld=t.pp+8 :172
 │   InitGlobalViews :181-188  exchange 按 groupid 偏移、iall 紧随其后、state=iall 尾部
 │   InitLocalViews :191-204  UB 槽位: rm=20000 panel=rm piv=40000 tmp=41024 idx=42048
 │       perm=43072 invs=43584 broad=44096 raw=45056 ofs=raw 别名 red=47872
 │   FinalResult(failed) :207-219  每核 Store 失败位→Sync→DataCopy 汇总→any==0
 │   SharedInverseBlock10 :77-91  逐 group AssessGroup；N==256 才查 2⁻⁴⁶ 敏感度 :85-88
 │   AssessGroup :278-292  cut2=max(atol²,aa·rtol²) :282
 │       gAccept: bb==0&&cut2·ii<0.25f  gBounded: <25.0f :283
 │   AssessBatch :442-459  Store asq/isq/bad→Sync→DataCopy→Block12 树归约→Block10→sensitive 复位 :454-457
 │   CheckSpectralBound :324-334  unbounded>0 才做：PowerNorm 估 A 与 A⁻¹ 谱范数，
 │       spectralCut=max(atol², ap·rtol²·4) :330，myOk&&cut·ip·4<25 才 accept :331
 │   BuildOutputIndices :222-233  outputIndices 倍增构造（Adds step·/8·4）
 │   WriteBf16Inverse :261-275  逐列 Cast(RINT)+标量打包SetValue(i·16)+步距写
 └─ SharedInverseBlock7/8 :19-46  batch>1&&group≥3 时核数劈半（left/rightCores）重算列宽
       同样带 leftCols·(pp+8)≤19000 && rightCols·(pp+8)≤19000 双闸门 :25
```

**关键代码摘录**：

Pivot 的两形态（state impl1:75-88）——N==256 连 SetMaskCount 都省了：

```cpp
if constexpr (N == 256) {
    WholeReduceMax<float, false>(mat[40000], tmp, 64, 4, 1, 1, 8);   // :76 4 段一次出
    ...
    GetReduceMaxMinCount(maximum, indexBits);
    IndexBits selected; selected.value = indexBits;
    return selected.bits;                                            // :88
}
SetMaskCount();                                                       // :90 通用形态
SetVectorMask<float, MaskMode::COUNTER>(0, t.p);                      // :91 计数掩码圈定 p 列
WholeReduceMax<float, false>(mat[40000], tmp, 64, 1, 1, 1, 8);
```

Update 的 N==256 四象限（state impl1:181-189）——broad/opposite 双 Brcb 交替喂象限：

```cpp
auto opposite = mat[38912];
Brcb(broad, tmp, (c1 - c0 + 7) / 8, {1, 8});                          // :183
Brcb(opposite, tmp, (c1 - c0 + 7) / 8, {1, 8});                       // :184
MulAddDst(mat[c0 * ld], piv, broad, 64, c1 - c0, {1, 1, 0, 33, 0, 1});
MulAddDst(mat[c0 * ld + 64], piv[64], opposite, 64, c1 - c0, {1, 1, 0, 33, 0, 1});
MulAddDst(mat[c0 * ld + 128], piv[128], broad, 64, c1 - c0, {1, 1, 0, 33, 0, 1});
MulAddDst(mat[c0 * ld + 192], piv[192], opposite, 64, c1 - c0, {1, 1, 0, 33, 0, 1});
```

幂迭代估谱范数（state impl1:241-258）：

```cpp
for (uint32_t j = 0; j < t.p; j++) {
    x.SetValue(j, (float)((int32_t)((j * 17 + 13) % 31) - 15));       // :242 伪随机测试向量
    idx.SetValue(j, j * 32);  perm.SetValue(j, j * 64);
}
for (uint32_t r = 0; r < ac; r++) {
    PowerRow(batch, firstRow + r, false, inverse, cache[r * t.pp]);   // :248 行缓存
    PowerRow(batch, firstRow + r, true, inverse, cacheT[r * t.pp]);   // :249 转置缓存
}
float nx = NormRoot(Dot(x));  Muls(x, x, nx > 0 ? 1.0f / nx : 0.0f, t.pp);  // :251-252
for (uint32_t it = 0; it < 4; it++) {
    estimate = PowerMultiply(cache, x, y, vals, firstRow, ac, 0);     // :256 x→y
    PowerMultiply(cacheT, y, x, vals, firstRow, ac, t.pp);            // :257 y→x（exchange 偏移 pp）
}
```

CheckSpectralBound 的 4 倍裕度闸门（state impl2:327-333）：

```cpp
if (unbounded > 0) {
    float ap = PowerNorm(batch, false), ip = PowerNorm(batch, true);  // :328 A 与 A⁻¹ 谱范数
    float spectralCut = t.atol * t.atol > ap * t.rtol * t.rtol * 4.0f
                            ? t.atol * t.atol : ap * t.rtol * t.rtol * 4.0f;
    if (myOk && spectralCut * ip * 4.0f < 25.0f) accept = true;       // :331
}
```

### 1.2 scalar 家族（82+418+133 行）——CPU 式兜底：Householder 双对角 + Wilkinson QR + 一轮 Jacobi polish

```
PinvScalar<T>   单核小矩阵全流水兜底；Init 194560B 全量 UB（impl2:80）
 ├─ UB 布局（impl2:82-99）: wc=0 vc=p·qp u=38400 v=38912 h=39424 hv=39936 a=40448
 │   b=40960 tmp=41472 tmp2=41984 red=42496 d=43008 e=43520 norms=44032 out=44544
 │   raw=32768·4/sizeof(T)  offsets=45568  bfOffsets=46080
 ├─ 列缓存双形态 ReadCol/WriteCol :87-107  t.cached → UB 内 Adds(·,·,0) 拷贝；否则 GM DataCopy
 ├─ FastInverse(N=0) :152-188  快路径试算：
 │   入口闸: m!=n || p>64 直接 false :154-155
 │   复用 io.h 三件套: PinvLoadTiny :149 / PinvTinyEliminate :141 / PinvStoreTiny :186
 │   anorm=Σ|mat|² :163-168 ==0 早退 :168-169
 │   验收 threshold·ix < 0.25f :183-184  ← 比 tiny 的 25.0f 严 100 倍（试算合格才采用）
 ├─ Bidiagonal() :230-269  Householder 左右交替化双对角：
 │   逐列 scale=MaxAbs → 预缩放 1/scale :240-243（防溢出）
 │   ss=Dot(u,u); f=u[k]; g=−Signed(√ss,f); beta=f·g−ss :244-246
 │   逐列 factor=Dot(u,a)/beta → Axpy :249-255（标准 Householder 应用）
 │   BidiagonalBlock100 :192-228  右侧 Householder（hv 累积后一 Axpy 回写）
 ├─ DiagonalQR() :381-391  tol=anorm·1.1920928955078125e-7f :389（= FLT_EPSILON，无注释）
 │   DiagonalQRBlock104 :344-379  从 k=p−1 往回扫；每 k 至多 80 轮迭代 :347
 │     分裂点搜索 l: |e[l]|≤tol 或 |d[l−1]|≤tol :350-357
 │     QRShift :271-283  Wilkinson 位移；x==0 或 denominator==0 回退无位移 :275-276
 │       （此处是全批文件唯一成句注释："A zero diagonal or an underflowed denominator
 │         requires an unshifted QR step." :274）
 │     DiagonalQRBlock103 :289-318  逐对 Givens 消 e[i]，Rotate(true,j,i,c,−s) 同步旋 V :308
 │   e[l] 清零、z<0 时翻 V 列符号 :361-367
 ├─ RebuildAndPolish() :393-418  先 U=A·V 重构左矩阵 :395-405
 │   再一轮循环赛式 Jacobi polish: aa/bb/ab 三 Dot，|ab|≤2e-7·√(aa·bb) 跳过 :410-412
 │   tau=(bb−aa)/(2ab)，c/s 稳定公式 :413-414，Rotate(false)×Rotate(true) :415-416
 └─ Run(tryFast,start) :102-133  tryFast&&m==n 先试 FastInverse；失败落 Bidiagonal
     →DiagonalQR→RebuildAndPolish→Assemble 全流水；Assemble :55-71
     norms[j]=|d[j]|>max(atol,largest·rtol)&&sq>0 ? 1/sq : 0 :63-67（逐奇异值置零）
     AssembleBlock101 :18-53  m≥n 行优先 y=Σ(v_k·norm·u_k)；否则列优先 :20-52
```

**关键代码摘录**：

Wilkinson 位移与它的唯一注释（scalar impl1:271-283）：

```cpp
float denominator = 2 * hh * y;
// A zero diagonal or an underflowed denominator requires an unshifted QR step.   :274
if (x == 0.0f || denominator == 0.0f) return x;
float f = ((y - z) * (y + z) + (g - hh) * (g + hh)) / denominator;               // :277
g = Hyp(f, 1);                                                                   // :278
float signedNorm = f + Signed(g, f);
if (signedNorm == 0.0f) return x;
return ((x - z) * (x + z) + hh * (y / signedNorm - hh)) / x;                     // :282
```

FastInverse 的 0.25 验收（scalar impl1:182-185）：

```cpp
float ix = red.GetValue(0);
float threshold = t.atol * t.atol > anorm * t.rtol * t.rtol ? t.atol * t.atol : anorm * t.rtol * t.rtol;
if (!(threshold * ix < 0.25f)) return false;        // :184  试算不合格→回落全流水
```

### 1.3 jacobi 头 + impl2（90+172 行）——Gram 入口与 20-sweep 收敛环

```
pinv_jacobi.h
 ├─ SpecializedInverse<T,N> :18-31  noinline+aligned(128) 分派器：
 │   fp32&&N==199 → PinvInverse199<T,N,true>；否则 ParallelInverse<T,N> :22-30
 ├─ WideInPlaceInverse<T> :33-40  N=0 专用（StaticShape=false）走 PinvInverse199<T,199,false>
 └─ PinvJacobi<T> 类声明 :42-86  FormGram/GramOutput/RunBlock60/Run 公开

pinv_jacobi_impl2.h
 ├─ FormGram(gram) :18-52  Gram 矩阵预计算：
 │   chunk=16384/qp capped 64 /8·8 :23-26
 │   先每核把自己那部分列缓存进 work GM（c=part; c+=group）:31-34 → Sync
 │   分块: cache 列块入 UB :39，每行 row（跨核步进）对 kc 列逐个 Dot(u,cache) :41-44
 │   标量写 out 后 DataCopyPad gg[(batch·p+row)·p+cc] :45-47
 ├─ GramOutput(inverse) :54-80  Gram 的逆直接乘回原矩阵：
 │   逐行 vj=ig[行] → out=Σ u_col·vj[col]（Axpy 逐列）:64-74 → y 写 GM → Sync → Refine
 ├─ RunBlock60Block64 :84-95  part==0 核扫 ns 最大范数→state
 ├─ RunBlock60(blocks,circle,pairs) :99-127  20 sweep 上限 :102
 │   每轮 mx=Load(state) → tiny=0.01·max(atol²,mx·rtol²) :103-104
 │   循环赛配对同 impl1（j=(round+pair)%circle, k=(round+circle−pair)%circle）:106-111
 │   Pair 返回 changed → 收敛标志 Store→Sync→Block64 汇总→
 │   GetBlockIdx()==0 汇总 any→Store(state[(blocks+groups)·8]) :117-122
 │   any==0 → break :124-125
 └─ Run() :129-172  逐 batch（跨 groups 步进）:133
     逐列 ReadInput→Dot 范数→work/vg 初始化（v=e_col 单位向量）:139-149
     part==0 扫最大范数 :151-159 → circle=(p+1)/2·2−1 :161 → RunBlock60 :162
     →Rebuild→threshold2=max(atol²,mx·rt²) :164-165→逐行 OutputRow→Refine
```

### 1.4 parallel_inverse 家族（128+433+251 行）——通用主力：向量消元 + cube refine

```
ParallelInverse<T,N> : private PinvInverseState<T,N,true>   （pinv_parallel_inverse.h:18）
 ├─ cubePrecision=true; FP32Cube *cube=nullptr :21-22   ← fp32 cube 单元句柄，可空
 ├─ CubeRefineBlock78 :21-65  cube 版 refine（P=256 编译期常量 :26）：
 │   residual=inv·A: SetTensorA(inv[row0·P]) SetTensorB(savedA) SetTail(rows,P,P)
 │     IterateAll(residual[row0·P]) :28-32
 │   UB 内取负 + 对角位 +1（mask=1<<(c%8) 的 Adds）:35-41
 │   corr=residual·inv 再一次 IterateAll :46-50
 │   Add(inv 旧值) 后 16 行一组 FastTranspose16x256 输出 :53-63
 ├─ 行分档 CubeRefineBlock83Block85 :69-110  按 group 档位分 256 行：
 │   group≥12: aic<4 → 48 行/核，aic∈[4,6) → 32 行 :72-79
 │   group≥10: aic<3 → 64 行，aic∈[3,5) → 32 行 :80-93
 │   否则    : aic<4 → 64 行 :89-92
 │   CubeRefineBlock83 只让偶数 part 参与（(part&1)==0）:101
 ├─ CubeRefine(batch) :112-125  state 里三块 P×P（residual/savedA/corr）按 batch 偏移
 │   算完若 batch+groups<batch 总数才 Sync :122-123；outputReady=true :124
 ├─ CubeCorrection(batch) :127-155  CubeRefine 的后续：每核 32 行 corrected= residual·inv
 │   →Sync→16 列分核 Add inv→FastTranspose16x256→DataCopyPad 输出 :142-153
 ├─ 向量版批量点积 RefineInverseBlock66Block67Block72Block81 :162-194
 │   一行 row 对 kc 列同时算点积：
 │     Mul(products, mat列块, row, 64, ac, {1,1,1,wp/8,wp/8,0}) 逐 64 段 :171-174
 │     WholeReduceSum(sums, products, 64, ac·segments, 8/segments,1,8) :178
 │     BlockReduceSum(out, sums, blocks,64,...) 二次归约 :182
 │     Muls(out,−1) → 对角位 out[r−cc]+1 :184-188 → DataCopyPad 步距写 residual GM :191
 ├─ N==199 与 N 其他 分用不同 UB 槽位与路径 :285-315
 │   N==199: row=38000 products=24576 sums=32768 values=33152 aCache=16384 :286-294
 │   其他:   row=41472 out=44096 sums=40960 :302
 │   cacheA = owned·wp ≤ 8192 才缓存 A 行 :296/310
 ├─ RefineInverse(batch) :393-423  三路调度：
 │   N==256&&fp32&&cube&&cubePrecision → CubeRefine 直接返回 :395-400
 │   N>0&&fp32 → BuildResidualBlock+SharedInverseBlock5 系（GM residual）:360-369
 │   否则 → Block67 向量点积路径 :377
 │   wp=64；while(wp<pp) wp*=2 :406-408（对齐 2 幂工作宽）
 └─ RunBlock97 :211-243（impl2）  主循环体：
     LoadBatchInput(batch,base,ac) :220（impl2:190-207 载列+RunBlock94 存 savedA+asq）
     补单位阵: mat[c·ld+first+c−pp]=1 :221-224
     RunBlock70(bad,c1) 消元主循环 :229
     RunBlock74(invall,isq) 逆重排+isq :232
     AssessBatch → RunBlock93（needs>0 → CheckSpectralBound+RefineInverse）:233-234
     !accept → failed :235-236
     早退: batch≤groups && unbounded==0 && !sensitive && outputReady :237-238
     否则 SharedInverseBlock9 输出 :239
   Run() :245-251  RunBlock97 成功即 true；否则 FinalResult(failed)
```

**关键代码摘录**：

cube 版残差修正（parallel impl1:28-41）：

```cpp
cube->SetTensorA(inv[row0 * P]);
cube->SetTensorB(savedA);
cube->SetTail(rows, P, P);
cube->IterateAll(residual[row0 * P]);                          // :31 residual=inv·A
cube->End();
DataCopy(this->mat, residual[row0 * P], rows * P);
...
Muls(this->mat, this->mat, -1.0f, rows * P);                   // :35
for (uint32_t r = 0; r < rows; r++) {
    uint32_t c = row0 + r;
    uint64_t mask[2] = {1ULL << (c % 8), 0};                   // :39 对角位 +1
    Adds(this->mat[r * P + c / 8 * 8], this->mat[r * P + c / 8 * 8], 1.0f, mask, 1, {1, 1, 8, 8});
}
```

批量点积流水（parallel impl1:171-191）：

```cpp
for (uint32_t q = 0; q < wp; q += 64)
    Mul(products[c * wp + q], this->mat[c * wp + q], row[q], 64, ac,
        {1, 1, 1, (uint8_t)(wp / 8), (uint8_t)(wp / 8), 0});   // :172 kc 列 × 一行批量乘
...
WholeReduceSum(sums[c * 8], products[c * wp], 64, ac * segments, 8 / segments, 1, 8);
...
BlockReduceSum(out, sums, blocks, 64, 1, 1, 8);                // :182 二级归约
Muls(out, out, -1.0f, blocks * 8);                             // :184
if (r >= cc && r < cc + kc)
    out.SetValue(r - cc, out.GetValue(r - cc) + 1.0f);         // :187 对角位回填
DataCopyPad(residual[cc * this->t.pp + r * 8], out,
            {(uint16_t)blocks, 32, 0, (this->t.pp - 1) * 32, 0});  // :191 8-float 步距散写
```

### 1.5 deferred256 + inverse199 头（310+256+81 行）——延迟 refine 变体与裸内建下沉

```
PinvDeferred256<T,N> : private PinvInverseState<T,N,true>   （pinv_deferred256.h:18）
 ├─ needsRefinement :19
 ├─ RefineInverse(batch) :21-25  ← 不算 refine！只打标 needsRefinement=true, outputReady=true
 ├─ NeedsRefine() :28-31  ← 给外部调度器（ParallelInverse::RefineOnly）查询用
 ├─ InitBlock16 :33-44  N==256&&fp32 面板宽自调:
 │   singleCols=(pp+group·8−1)/(group·8)·8; singleCols·ld≤19000 才采纳 :36-41
 │   （与 inverse199 InitBlock50 同一闸门；state SharedInverseBlock7 的双闸门 :25 是另一形态）
 ├─ Init :46-55  mat=LocalTensor(VECCALC,0,48640) 直取（不经 InitBuffer，与 inverse199 同）
 ├─ RunBlock10Block11Block15 :57-93  接收侧逐列消元（软流水版）：
 │   bCur/oCur 与 bNxt/oNxt 奇偶槽交换 :65-66
 │   j+1<stop: 先 q0 象限 MulAddDst :75 → Gather 下一行 :77 → q1 更新 :78
 │     → Brcb(bNxt/oNxt) :80-81 → q2/q3 更新 :82-83  ← Gather 藏在象限更新之间
 │   j+1==stop: 4 条平铺 MulAddDst :86-89
 ├─ RunBlock10Block12Block14 :125-156  owner 侧逐列消元：
 │   And 半字掩掉已消行 :130-132 → Pivot :133 → 先 Gather+双 Brcb 备下一列 :136-139
 │   → PreparePivot :141 → Muls(piv,−inv) :145 → 4 象限 MulAddDst :148-152
 ├─ RunBlock10 :177-196  消元主循环（pc+=panelCols; slot 奇偶 :181-182）
 │   owner: 消元→发布 exchange→RestoreOwnerRows+Update :183-191
 │   接收: RunBlock10Block11 :95-121（N==256 走 ReceiverFixed256 :104，否则模板软流水 :106-118）
 │   piv 复位哑槽 mat[40000] :194
 ├─ RunBlock17 :198-228  逆按 perm 散回 invall+isq:
 │   ShiftLeft(idx,perm,2) :203 → 逐列 Gather rm :205-207 → Mul invs :208-210
 │   DataCopy(invall[perm·pp]) :212-214 → rm·rm 外积 WholeReduceSum 两级 :215-226
 ├─ RunBlock23 :232-239  needs>0 → CheckSpectralBound + RefineInverse（=打标）
 ├─ LoadBatchInput :254-269  载列→RunBlock24 存 savedA→SharedInverseBlock15 算 asq
 │   （Block15: impl2:146-158 4 路 MulAddDst 自外积→Add 树归约）
 │   idx 初值 0x7fffffff :266  ← 位图"全活跃"哨兵
 └─ RunBlock25/Run :271-310  与 parallel RunBlock97/Run 几乎逐行同构；
     早退判定同样在 :294-296

pinv_inverse199.h 头本体：类声明 :18-85 + **裸内建函数族** :87-252
 ├─ FactorOwnerFixed256Block36Block55 :87-101  vgather 单元素取行 + vbrcb 双份广播
 ├─ FactorOwnerFixed256Block36Block58 :103-114  vmla 四象限（m+c0·264 基址，stride 33）
 ├─ FactorOwnerFixed256Block36 :116-162  owner 消元内建版：
 │   vand 掩已消行 :126 → vcmax(..., Order_t::VALUE_INDEX) :128  ← 直接出"值+下标"
 │   GetReduceMaxMinCount+union 回下标 :130-140（与 Pivot 同法）
 │   value 闸 1e-20f :144-147 → piv[256]=row, piv[257]=inv :151-152
 │   used[row]=0, perm/invs 记录 :153-155 → vmuls(piv,−inv) :158 → 四象限 vmla :160
 ├─ FactorOwnerFixed256(pc,count) :164-180  noinline 静态入口：
 │   ASCEND_IS_AIV 保护 :166；__ubuf__ float *m=(__ubuf__ float*)0 起零基址 :168
 │   panel=m+20000 tmp=m+41024 used=m+42048 perm=m+43072 invs=m+43584 :169-173
 │   （裸指针槽位与 state InitLocalViews 完全一致——两套 API 共用同一 UB 地图）
 ├─ ReceiverFixed256Block42 :182-225  接收侧内建版软流水：
 │   奇偶 bc/oc/bn/on 四槽互换 :191-194
 │   vgather 前后 set_vector_mask 三段式 :205-207（(1<<ac)−1 圈有效 → 恢复 −1）
 │   q0→Gather→q1→vbrcb→q2/q3 同 deferred256 模板版结构 :203-216
 └─ ReceiverFixed256 :227-252  noinline 静态入口，首列 perm/invs/used/Gather 先备 :237-248

pinv_inverse199_impl2.h（81 行）
 └─ LoadBatchInput :19-33 / RunBlock53 :37-73 / Run :75-81
     RunBlock53 与 deferred RunBlock25 同构；差异：判定段不封装 AssessBatch，
     直接 Store+Sync+DataCopy+Block12+RunBlock47 :52-65（inverse199 专属路径）
     sensitive 复位 :61-64 → RunBlock52 → RunBlock32 输出 :68
```

**关键代码摘录**：

裸内建主元搜索（inverse199.h:126-153）：

```cpp
__ubuf__ float *col = m + j * 264;
set_vector_mask((uint64_t)-1, (uint64_t)-1);
vand((__ubuf__ uint16_t *)tmp, (__ubuf__ uint16_t *)col, (__ubuf__ uint16_t *)used, 4, 1, 1, 1, 8, 8, 8);
PipeBarrier<PIPE_V>();
vcmax(m + 40000, tmp, 4, 1, 1, 8, Order_t::VALUE_INDEX);          // :128 直接带下标出
...
float value = col[row];
if (!(value > 1e-20f || value < -1e-20f)) { bad = true; value = 1.0f; }  // :144-147
__ubuf__ float *piv = panel + j * 264;
col[row] = 0.0f;  piv[256] = float(int32_t(row));  piv[257] = inv;       // :150-152
used[row] = 0;  perm[pc + j] = row;  invs[pc + j] = inv;                  // :153-155
```

接收侧掩码三段式（inverse199.h:205-207）：

```cpp
set_vector_mask((uint64_t)0, ((uint64_t)1 << ac) - 1);            // :205 只开有效行
vgather((__ubuf__ uint32_t *)(m + 41024), (__ubuf__ uint32_t *)(m + 45056), nextRow * 4, 8, 1);
set_vector_mask((uint64_t)0, (uint64_t)-1);                       // :207 恢复全开
```

延迟 refine 打标（deferred256:21-31）：

```cpp
__aicore__ inline void RefineInverse(uint32_t batch)
{
    needsRefinement = true;        // :23  第一遍不算，只记"欠一次 refine"
    this->outputReady = true;      // :24  同时把输出置"已备"，让主循环能早退
}
__aicore__ inline bool NeedsRefine() { return needsRefinement; }
```

### 1.6 common.h + io.h（68+155 行）——小而硬的公共件

```
pinv_common.h
 ├─ FP32Cube 类型别名 :24-26  Matmul<ND,ND,ND> 全 GM fp32 cube
 ├─ PinvBatchAssessment :28-34  needs/unbounded/accept/myOk/sensitive 五字段判定包
 ├─ LocalSync<H> :36-40  SetFlag<H>(EVENT_ID0)+WaitFlag —— 手写事件闸（比 PipeBarrier 窄化）
 ├─ FastTranspose8x256 :42-54  TransDataTo5HD 16 目标张量：dst 8 个 + scratch 8 个，
 │   sources[i+8]=sources[i] 复用（伪 16 源凑 5HD 形参）:50-51
 └─ FastTranspose16x256 :56-68  dst 8×2 列交错布局，sources 真取 (i+8)·256 :63-65

pinv_io.h
 ├─ PinvWriteOutput :18-31  fp32 直写 / bf16 Cast(RINT)+2B 写，前后 PIPE_ALL
 ├─ PinvTinySum :33-56  两级归约：count≤64 一次；>64 先 second 再 dst :46-54
 ├─ PinvTinyEliminate :58-93  tiny 消元本体（k21 只见调用点，本体在此）：
 │   Gather 取列 :65 → Abs :67
 │   mask=((~0ULL)<<j)&((1<<n)−1) 的 WholeReduceMax :69-70  ← 掩掉 j 前已消列
 │   pi 从 red 位重解释回下标 :73
 │   mx²<anorm·1e-10 → false :74-75（主元下限=相对秩阈值）
 │   Muls(v, mat[pi·width], −inv, span) :77 → Brcb(h,u) :78
 │   按 64 段 MulAddDst {1,1,0,width/8,0,1} :80-83
 │   行交换: pi≠j 时 Adds 复制再 Muls 覆写 :85-89  ← 交换用"复制+覆写"而非 swap
 ├─ PinvLoadTiny :95-107  fp32 一次 2D DataCopyPad 补零；bf16 逐行读+Cast
 ├─ PinvReadInput :109-142  双形态列读取：
 │   m<n: 按列连续 DataCopyPad :116-123
 │   m≥n: 按行步距读 + Gather 转置 :125-128；bf16 时 32 列分段 Cast+Gather(bfOffsets 步距 64) :130-139
 └─ PinvStoreTiny :144-155  fp32 一次 2D 写（V_MTE3/MTE3_MTE2 双闸）；bf16 逐行 PinvWriteOutput
```

**关键代码摘录**：

FastTranspose16x256 的 5HD 布局（common.h:60-67）：

```cpp
for (uint32_t i = 0; i < 8; i++) {
    destinations[2 * i] = dst[i * 16];
    destinations[2 * i + 1] = dst[i * 16 + 8];      // :63 同一 dst 拆两个 8 列目标
    sources[i] = src[i * 256];
    sources[i + 8] = src[(i + 8) * 256];            // :65 真 16 行源
}
TransDataTo5HD(destinations, sources, {false, false, 32, 16, 1});
```

tiny 消元本体（io.h:69-89）：

```cpp
uint64_t mask[2] = {((~0ULL) << j) & (n == 64 ? ~0ULL : ((1ULL << n) - 1)), 0};
WholeReduceMax(red, tmp, mask, 1, 1, 1, 8);          // :70 只在未消列里选主元
...
uint32_t pi = red.template ReinterpretCast<uint32_t>().GetValue(1);  // :73 下标从第二 float 抠
if (mx * mx < anorm * 1e-10f) return false;          // :74 相对秩阈值 1e-10
...
if (pi != j) {
    Adds(mat[pi * width], mat[j * width], 0.0f, width);   // :86 行交换=复制
}
Muls(mat[j * width], v, -1.0f, span);                 // :89 覆写
```

---

## 二、好在哪里

1. **状态基类把"不变量"集中到一处**（state impl2:161-204）：`ld=pp+8`（:172）、UB 槽位表（:191-204）、`StaticShape&&N>0 强填 tiling`（:164-171）只写一遍；四个子类（ParallelInverse:parallel.h:18、PinvDeferred256:deferred256:18、PinvInverse199:inverse199.h:18、间接经 SpecializedInverse 分派）全部 private 继承——子类对外不暴露基类任何接口，编译期就锁死"外部只能调 Init/Run/NeedsRefine 级别的口"。裸内建函数族（inverse199.h:169-173）的 `__ubuf__` 偏移与 InitLocalViews 的 LocalTensor 槽位（impl2:191-204）**数值完全一致**（20000/41024/42048/43072/43584），两套 API 共用一张 UB 地图，改一处两处同步。
2. **延迟 refine 两阶段调度**（deferred256:21-25 + parallel impl2:18-22 RefineOnly）：第一遍消元+判定只花消元的钱，`outputReady=true` 让主循环能走早退（deferred256:294-296）；只有 NeedsRefine()==true 才进 ParallelInverse 的 RefineOnly 补 cube refine。对 batch 多、矩阵普遍良态的场景，把 refine 成本从"每 batch 必付"变成"按需支付"。
3. **cube 单元接管 fp32 refine 的两次 GEMM**（parallel impl1:28-50）：residual=inv·A 与 corr=residual·inv 各一次 `SetTail(rows,P,P)+IterateAll`，256×256 的乘法不占向量吞吐；对角位 +1 用 `1ULL<<(c%8)` 掩码 Adds（:37-41），输出用 FastTranspose16x256（common.h:56-68）免 Gather。向量核只做取负/加法/转置三件轻活。
4. **批量点积流水**（parallel impl1:171-191）：一行对 kc 列的点积压成"Mul 3 张量 64 段 × ac → WholeReduceSum(ac·segments) → BlockReduceSum 二级 → 对角位回填 → 8-float 步距 DataCopyPad 散写"。比逐列 Dot 少 ac 倍的 reduce 次数；residual 的 GM 布局（`residual[cc·pp+r·8]`，:191）与后续 SharedInverseBlock5 的读取布局对齐，零重排。
5. **行分档硬编码但成体系**（parallel impl1:72-110）：group≥12 → 4×48+2×32；≥10 → 3×64+2×32；否则 4×64；且只让偶数 part 参与 cube（:101 `(part&1)==0`）——奇数核去做向量侧活。三个档位覆盖 8/10/12/16 核配置，不用运行时搜索。
6. **裸内建下沉有掩码纪律**（inverse199.h:126-155, 205-207, 242-250）：vcmax 用 `Order_t::VALUE_INDEX` 一次拿"最大值+下标"（:128）；vgather 前后 set_vector_mask 三段式（:205-207）保证越界行不读；末尾统一恢复全开（:250）。比 LocalTensor 路径少一层 API 开销，且把掩码管理显式化。
7. **Wilkinson 位移的防御完整**（scalar impl1:274-282）：零对角/分母下溢/signedNorm==0 三个退化口全部回退无位移或直接返回，且是全批文件唯一成句注释的地方（:274）——生成器对数值防御点的注释保留，说明注释是"人审后补"的而非机器全删。
8. **scale 预缩放贯穿 Householder**（scalar impl1:240-243, 194-195）：Bidiagonal 每列先 MaxAbs 再 1/scale 归一到 ~1 量级再做 β 计算，与 tiny 的指数位预缩放（21 号文档 tiny:232-242）同一思想在标量域的翻版。
9. **FastInverse 试算验收比正式验收严 100 倍**（scalar impl1:184 `threshold*ix<0.25f` vs AssessGroup:283 `<25.0f`）：快路径只在"明显好"时才采用，边界情形回落全流水——失败回退路径的成本被验收阈值主动兜住。
10. **LocalSync<H> 把事件闸窄化封装**（common.h:36-40）：SetFlag/WaitFlag EVENT_ID0 一行封装，MTE2_V/V_MTE2/V_MTE3/MTE3_V/S_V/V_S/S_MTE3/MTE3_S 精确配对出现在每一处 GM↔UB 交接（如 parallel impl1:34/42/52/57/60，state impl1:37/39/46/274/301），没有散装 PIPE_ALL 泛滥——比我方散装窄化更系统。
11. **20-sweep 收敛环带 changed 全局广播**（jacobi impl2:102-126）：每 sweep 末尾 Store changed→Sync→part==0 核汇总 any→再 Sync 判定 break（:114-125）。收敛检测的状态机是显式的，不靠轮数兜底硬跑。

---

## 三、不容易想到的

1. **impl1/impl2 是文件切分不是策略分叉**（state.h:153-155；scalar.h:80-82；jacobi.h:88-90；parallel_inverse.h:126-128；inverse199.h:254-256）：每对 impl 文件按类声明次序劈开。判断"两份变体"要看**类**（Deferred256 vs ParallelInverse）而不是**文件**。按文件找差异会得出"impl2 只是 Init/Run"的错误结论。
2. **`__ubuf__ float *m = (__ubuf__ float*)0` 的零基址用法**（inverse199.h:168）：内建函数要裸指针，生成器直接用 0 当 UB 基址、偏移当绝对地址（m+20000=panel）。前提是内建函数不做地址校验。抄这个写法必须确认编译器/硬件不把 0 当非法地址。
3. **vcmax 的 Order_t::VALUE_INDEX 与 WholeReduceMax 的 indexBits 是同一能力的两个入口**（inverse199.h:128 vs state impl1:92-95）：API 层走 GetReduceMaxMinCount+union；内建层走 ORDER 参数。两处都要"位重解释回下标"，说明这是硬件固定行为，值得固化成模板工具。
4. **sensitive 判据的作用域差异**（state impl2:85-88 `if constexpr (N == 256)` vs inverse199 impl1 RunBlock47 无条件）：同一个 2⁻⁴⁶ 判据，state 共享版只在 N==256 生效，inverse199 专属版总是生效。生成器对共享代码加了模板限定而专版没有——抄的时候要选对出处，21 号文档把 inverse199:411 当无条件判据引用是对的，但若从 state 版抄就多了 N==256 限定。
5. **PowerNorm 的测试向量用伪随机整数序列**（state impl1:242 `(j·17+13)%31−15`）：幂迭代对"初始向量与特征向量正交"敏感，固定模式（全 1、单位向量）在特定矩阵上不收敛；小素数取模的伪随机保证跨 batch 多样性。4 轮上限（:255）是精度与成本的折中——只用于验收闸门不需要高精度。
6. **cache/cacheT 行列双缓存**（state impl1:238, 247-250）：估 ‖A‖ 和 ‖A⁻‖ 各需一次正向一次转置乘；转置行提前装载到 cacheT，PowerMultiply 里 y→x 直接用，避免转置 GEMM 或步距读。空间换时间的经典布局。
7. **exchange 的三段偏移协议**（state impl2:185-187 + state impl1:212-216, 257）：exchange 按 `groupid·2·cols·(pp+8)` 分组、PowerMultiply 的两轮交替用 offset 0 和 pp 两个槽（:256-257）、PowerNorm 返回值经 exchange 汇合——一个 GM 区被"分组×双槽"二维复用，没有额外分配。
8. **FastTranspose8x256 的伪源复用**（common.h:50-51）：5HD 指令固定 16 源 16 目标，8 行转置凑不满 16 源，就把 sources[i+8]=sources[i] 复制一份占位（dst 侧一半给 scratch）。把"指令形参固定"绕过去的最小代价方案。
9. **Assemble 的逐奇异值置零**（scalar impl2:63-67）：`norms[j]=|d[j]|>threshold&&sq>0 ? 1/sq : 0`——秩亏不是整体判据而是逐奇异值判据，且 `sq>0` 独立于幅度阈值（零空间方向的 u 列范数也可能是 0）。AssembleBlock101 里 `factor==0 continue`（:26-27, 42-43）让置零的奇异值贡献为空。
10. **RefineOnly 与 NeedsRefine 的组合拳**（parallel impl2:18-22 + deferred256:28-31）：ParallelInverse 暴露 RefineOnly() 只跑 CubeRefine 不跑消元——专为"Deferred256 第一遍发现欠 refine"的 batch 设计的续算入口。两个类通过 GM state 传递 residual/savedA（deferred256:246-249 RunBlock24 已把 A 存进 state），续算不需要重读输入。
11. **`threshold*ix<0.25` 与 `cut2*ii<0.25/25` 的域一致性**（scalar impl1:183-184 vs state impl2:282-283）：三处阈值都是"容差²·逆范数²"域，但 FastInverse 的 anorm 是全矩阵平方和、AssessGroup 的 aa 是分组平方和——同一公式在不同聚合粒度下复用，分组的可加性（21 号文档 §二.7）在这里扩展到了 assess 阶段。

---

## 四、容易想错的

1. **以为 0.25f 是笔误**（scalar impl1:184）：FastInverse 试算用 0.25，tiny 主路径用 25.0（21 号文档 tiny:99）。不是笔误——试算失败要付出"回落全流水"的代价，阈值必须保守；正式路径 25.0 是带裕度的放弃线。把 0.25 抄进正式路径会把大量本可接受的矩阵误杀成 failed。
2. **以为 19000 闸门只出现一次**（deferred256:37、inverse199 impl1:117〔k21 已录〕、state impl2:25 双份 `leftCols·(pp+8)<=19000 && rightCols·(pp+8)<=19000`）：同一 UB 预算约束在三处独立实现。改面板策略时三处都要动，漏一处就在特定核数/shape 组合下 UB 溢出（表现为静默数据错乱，不报错）。
3. **以为 idx 初值 0x7fffffff 是"未初始化哨兵"**（deferred256:266、parallel impl2:204）：它是 Gather 偏移表的"全活跃"状态——后半段会被 `idx.SetValue(row,0)`（PreparePivot:407）逐位清零。想成"待填充垃圾"而在中间读它，Gather 会按 0x7fffffff·4 偏移读越界 UB。
4. **以为 CheckSpectralBound 的 4.0f 是可调参数**（state impl2:330-331）：ap 侧 4.0f 和 ip 侧 4.0f 成对出现，等效于把谱范数估算的误差裕度平方化（4=2²）。PowerNorm 只有 4 轮迭代，估值偏小，4 倍裕度是补偿这个低估的。单独改一侧会破坏 `cut·ip·4<25` 的量纲平衡。
5. **以为 1e-20f 主元闸太小可忽略**（state impl2:398、inverse199.h:144）：fp32 下 1e-20 已在次正规区边缘，除以它得到的 inv≈1e20 会把整列放大溢出。bad 置位后以 1.0 顶替（:399-400）让消元继续走完但标记本 batch 失败——分支的目的不是数值修正而是"算完再判"。
6. **以为 CubeRefine 无条件更快**（parallel impl1:112-125 vs 393-423）：入口判 `cube && cubePrecision`（:396），cubePrecision 是成员变量（parallel.h:21）默认 true 但可被外部关掉。cube 版要求行分档覆盖满 256 行（69-110 的档位覆盖不完时 rows=0 跳过），非整档的行数组合下反而有核闲置。只有 N==256&&fp32 才有 cube 路径（:395）。
7. **以为 RebuildAndPolish 是完整 Jacobi 对角化**（scalar impl1:406-417）：它只有一轮全配对扫描（p(p−1)/2 对），没有 sweep 循环。它的定位是"QR 迭代后正交性的最后一次打磨"，不是独立求解器。想拿它当主算法会把精度卡在 2e-7 相对阈值附近不再下降。
8. **以为 FastTranspose8x256/16x256 通用**（common.h:42-68）：只支持 256 列宽、8/16 行两种规格（步距 256 硬编码 :50/:64/:65）。列宽变了 stride 全错。它是 cube refine 输出侧的专用件，不是库函数。
9. **以为 Update 的 {1,1,0,33,0,1} 与 UpdateGeneric 的 {1,1,0,ld/8,0,1} 可互换**（state impl1:186-189 vs 301）：N==256 快径的 dst-stride 33 对应"行距 264（=ld·8/8=33 的 8 倍语义）"且只写 64 宽四段；generic 版 stride=ld/8 是全宽写。pp≠256 时快径的分段基址（+64/+128/+192）越界。
10. **以为 RunBlock53（inverse199 impl2）与 RunBlock97（parallel impl2）/RunBlock25（deferred256）该抽公共函数**：三段 80% 同构（载入→消元→isq→判定→早退→输出），但 inverse199 版判定段手工展开（impl2:52-65 不走 AssessBatch），deferred/parallel 版走 AssessBatch（deferred256:290、parallel impl2:233）。生成器没抽公共体——手改时三处都要同步，且 inverse199 版的 sensitive 复位（:61-64）与 AssessBatch 内部的复位（state impl2:454-457）是两份实现。
11. **反面：交互边界处的静默假设**。Deferred256 的续算契约（needsRefinement 打标 → state 里的 residual/savedA 由 RunBlock24/RunBlock94 写好 → RefineOnly 续算）没有一处 assert 或注释声明（deferred256:244-252 与 parallel impl2:178-187 是两份近乎相同的 savedA 写入代码）。谁改了 state 的偏移公式 `(group·groups+1)·8 + batch·pp²`（deferred256:246-247、parallel impl1:401-403）而漏改另一处，refine 读到的是陈旧数据且不报错。零注释的跨类协议是这批生成代码最脆的地方。

---

## 五、与我方对照

我方 = snnu 致远队 v124（本地）/ v189（公开仓，见 09 号文档 §0）；k21 已对照部分不再重复。

| 维度 | beizhi（本批文件） | 我方 v124/v189 |
|---|---|---|
| 策略组织 | protected 基类集中不变量 + private 继承隔离接口（state impl2:161-204） | 策略间靠复制粘贴共享，偏移/槽位多处手抄 |
| 验收 | 三层：分组 cut2·ii<0.25/25（state impl2:283）→ 谱范数闸门 4 倍裕度（:330-331）→ 敏感度 2⁻⁴⁶（:86） | 单层 kernel 内判定 |
| refine | cube GEMM 两次 IterateAll（parallel impl1:28-50）+ 向量点积批量流水（:171-191）+ 延迟打标按需支付（deferred256:21-25） | refine 是 M 饥饿型 GEMM（09 §1③），无条件每 batch 执行 |
| 转置输出 | TransDataTo5HD 半转置（common.h:56-68） | Gather/步距 DataCopyPad |
| 标量兜底 | 完整 Householder+QR+polish 单核流水（scalar impl1:230-418） | 无兜底，快路径失败即 failed |
| UB 地图 | 一处定义两套 API 共用（impl2:191-204 ↔ inverse199.h:169-173） | 每文件自带偏移常量 |
| 同步 | LocalSync<H> 事件闸精确配对（common.h:36-40） | 散装 PIPE_ALL 密度 61.2‰ |

**三条可立即吸收**：

1. **延迟 refine 两阶段**（deferred256:21-31 + parallel impl2:18-22）：我方 T7/T8 教训（R2 已收）表明 shape 变化时 refine 开销占比剧烈波动。先判定后按需 refine 的结构对多 batch 场景是纯收益；我方 v189 的 refine 若改成"AssessBatch 通过即跳过"，等价于把 deferred256 的 needsRefinement 打标做成一个 bool。
2. **批量点积流水**（parallel impl1:171-191）：我方残差计算逐列 Dot（每次 reduce 一列）可改成一行×kc 列批量 Mul+WholeReduceSum(ac·segments)。reduce 次数从 kc 降到 ceil(kc/32) 量级。
3. **LocalSync<H> 事件闸封装**（common.h:36-40）：我方 R2 已证 `PIPE_MTE3` 窄化安全，但散装调用难审计。按 beizhi 方式封装成 `LocalSync<HardEvent::MTE3_V>()` 式的一行调用，每处交接可 grep 审计。

**三条反面（不要照抄）**：

1. **跨类零注释协议**（deferred256:246-249 ↔ parallel impl1:401-403 的 state 偏移公式）：契约靠两份重复代码对齐，无 assert 无注释。我方引入类似机制必须加一处静态断言或共享常量。
2. **19000/33/264/1e-20f/4.0f 全部裸魔数**（deferred256:37、state impl1:186、inverse199.h:124、state impl2:398、:330）：本批 16 文件合计仅 2 条语义注释（scalar impl1:177, 274，且 :177 是从 tiny:91 复制的同一条）。改任何一个数都要反向推导量纲，我方探针注释风格必须保留。
3. **三份同构主循环**（inverse199 impl2:37-73 / deferred256:271-301 / parallel impl2:211-243）：生成器不抽公共体的代价是改判定逻辑要同步三处（sensitive 复位就有两份实现：state impl2:454-457 与 inverse199 impl2:61-64）。我方吸收其算法时必须先抽公共函数再改。

---

## 附：核对记录

写完后 grep 复核行号：state impl1:75-88/90-91/183-189/242/247-250/255-258 ✓；state impl2:25/85-88/164-171/191-204/282-283/330-331/398-401/454-457 ✓；scalar impl1:184/240-243/274/289-318/347/389/410-414 ✓；scalar impl2:26-27/63-67/80-99 ✓；jacobi impl2:23-26/102-127/161 ✓；parallel.h:18/21-22 ✓；parallel impl1:26/28-41/69-110/112-125/171-191/285-315/395-400/406-408 ✓；parallel impl2:18-22/178-187/204/211-243 ✓；deferred256:18-31/36-41/65-66/104/181-182/246-249/266/294-296 ✓；inverse199.h:126-155/164-180/168-173/205-207/242-250 ✓；inverse199 impl2:52-65/61-64 ✓；common.h:36-40/42-68 ✓；io.h:44-54/58-93/69-89/109-142 ✓。注释实测数字：本批文件注释中无 μs/% 实测数据；语义注释共 2 条（scalar impl1:177 与 :274），已全文抄录并标行号。
