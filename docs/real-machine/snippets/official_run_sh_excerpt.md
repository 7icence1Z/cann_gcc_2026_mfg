# 官方样例 run.sh 关键片段（摘录，非全文）

来源：
- `gitee.com/ascend/samples`  master
  `operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationTilingNeo/run.sh`
- URL: https://raw.giteeusercontent.com/ascend/samples/raw/master/operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationTilingNeo/run.sh

抓取日期：2026-11-18　证据等级：官方开源仓（CANN 社区样例仓）

⚠️ **为什么不给全文**：`web_fetch` 回来的正文里 shell 的 `&&` 被 HTML 实体吞掉了（只剩空格），
照抄会得到一个**语法错误的脚本**。所以这里只摘**我确认无误的行**，并明确标注哪几处是原文丢失点。
**要完整脚本请直接打开上面的 URL。**

## 1. SOC 白名单（`-v/--soc-version` 的合法取值，明确含 Ascend910B3）

```bash
VERSION_LIST="Ascend910A Ascend910B Ascend310B1 Ascend310B2 Ascend310B3 Ascend310B4 \
Ascend310P1 Ascend310P3 Ascend910B1 Ascend910B2 Ascend910B3 Ascend910B4"
```

`RUN_MODE_LIST="cpu sim npu"`，默认 `SOC_VERSION="Ascend310P3"`（**用 910B3 必须显式 -v**）。

## 2. 三种模式的 `LD_LIBRARY_PATH`（这是最有价值的一段）

```bash
# cpu 模式：三段都要
export LD_LIBRARY_PATH=${_ASCEND_INSTALL_PATH}/tools/tikicpulib/lib:${_ASCEND_INSTALL_PATH}/tools/tikicpulib/lib/${SOC_VERSION}:${_ASCEND_INSTALL_PATH}/tools/simulator/${SOC_VERSION}/lib:$LD_LIBRARY_PATH

# sim 模式：只要 simulator 那段
export LD_LIBRARY_PATH=${_ASCEND_INSTALL_PATH}/tools/simulator/${SOC_VERSION}/lib:$LD_LIBRARY_PATH
```

⇒ 三个路径：`tools/tikicpulib/lib`（`libtikicpulib_*.so` 所在）、
`tools/tikicpulib/lib/${SOC_VERSION}`（产品相关的 cpudebug 库）、
`tools/simulator/${SOC_VERSION}/lib`（仿真器库，CPU 模式也需要，因为 tikicpulib 复用了它）。

## 3. 构建

```bash
cmake -B build \
      -DRUN_MODE=${RUN_MODE} \
      -DSOC_VERSION=${SOC_VERSION} \
      -DCMAKE_BUILD_TYPE=Debug \
      -DCMAKE_INSTALL_PREFIX=${_ASCEND_INSTALL_PATH}/samples/operator/ascendc/0_introduction/3_add_kernellaunch/${SAMPLE_NAME}/build_out \
      -DASCEND_CANN_PACKAGE_PATH=${_ASCEND_INSTALL_PATH}
cmake --build build -j
cmake --install build
```

注意 `-DASCEND_CANN_PACKAGE_PATH=` **必须显式给**——`cmake/cpu_lib.cmake` 拿它拼 `tikicpulib` 的
`CMAKE_PREFIX_PATH`，不给就 `find_package(tikicpulib)` 失败。

## 4. 运行

```bash
# npu
msprof op --application=./ascendc_kernels_bbit
# sim
msprof op simulator --application=./ascendc_kernels_bbit
# cpu
./ascendc_kernels_bbit
```

（`RUN_WITH_TOOLCHAIN=1` 时才套 `msprof`；否则三种模式都是裸跑 `./ascendc_kernels_bbit`。）

## 5. 校验

```bash
md5sum output/*.bin
python3 scripts/verify_result.py output/output_z.bin output/golden.bin
```

⇒ **注意这行**：sim/cpu 两种模式的「输出 buffer 内容」都是 **app 自己写文件**（`WriteFile`），
`msprof op simulator` 并不替你导出输出数据。这条在 `HIASCEND-CPU-DEBUG.md` §2.5 有引用。

## 6. 原文丢失点（照抄需注意）

- 脚本开头的 `CURRENT_DIR=$( cd $(dirname ${BASH_SOURCE:-$0}) && pwd )` —— 抓取结果里 `&&` 丢失；
- 目录创建语句 `mkdir -p ... && rm -rf ...` 一类同样受 `&&` 丢失影响。
⇒ **不要从这份摘录复制整脚本**，只复制上面第 2/3/4 节的单行。
