import io, os

VERDICTS = {
    'v442-mixonly': ('6b012fdb85ad43bbe03876fc',
                     '**8/8 Pass**，µs `[21.273, 20.773, 79.173, 1562.629, 1013.290, 507.513, 25.664, 25.230]`。\n'
                     '⇒ **MIX 形态（KERNEL_TYPE_MIX_AIC_1_2 + SetBlockDim(20) + matmul 空桩）在这台机器上通**，'
                     '探针本身第一次有了可归因的基线。'),
    'v443-probe2': ('6b0130c185ad43bbe03a0661',
                    '**Runtime Error**。去自旋 + workspace 提到 1 MiB 两刀都切了仍然 RE\n'
                    '⇒ 自旋与 workspace 大小**不是**病灶（两条嫌疑同时排除）。'),
    'v444-aiconly': ('6b0131cd85ad43bbe03c2c2f',
                     '**Runtime Error**。AIC 臂只剩 2 句 `__gm__` 标量写仍 RE\n'
                     '⇒ 「AIC 侧标量 GM 访问」是当时最省事的解释，但它与 v448 一起把解释空间压到\n'
                     '「AIC 臂只要有活就崩」或「我们搭的 L1/L0 暂存与框架预留冲突」两支。'),
    'v445-aicexport': ('6b01337685ad43bbe03f5280',
                       '**Compile Error**。真因 = 拼接区间取到 `}  // namespace radprobe` 末尾，'
                       '把 `using namespace AscendC;` 与 `matmul` 桩一起删掉（见 v448 NOTES §1）。'),
    'v446-aicexport2': ('6b0135a885ad43bbe0436300',
                        '**Compile Error**。同一个拼接 bug 未修全。'),
    'v447-aicexport3': ('6b0138ac85ad43bbe048f6d2',
                        '**Compile Error**。根因 = 注释里的 `` `n `` 被 PowerShell 展开式 here-string 解释成换行，'
                        '落盘成 `amespace matmul { … }` 残句（见 v448 NOTES §1）。'),
    'v448-aicexport4': ('6b013b1385ad43bbe04e2e14',
                        '**Runtime Error**。语法门通过（本地 `check_probe.py` SYNTAX OK），AIC 侧**零 `__gm__` 标量访问**、'
                        '只留 `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` → `Fixpipe<int8>`；'
                        'AIV 侧在 `Process()` 前用标量 `SetValue` 铺 4096 个 1.0f、之后用 int32 读 1024 个 word。\n'
                        '⇒ **两个未分离的变量**：(a) AIC 的 cube 链本身；(b) AIV 那 4096 次 workspace 标量写。\n'
                        '⇒ 下一发（`v449`）把 (b) 拿掉，只剩 (a)：Pass/WA 都表示 cube 链**不崩**，'
                        '那时病灶就是 AIV 的 GM 标量铺垫，换 `Duplicate` 即可；RE 则 cube 线止损。'),
}


def patch(pkg, sid, verdict):
    p = os.path.join('ops', 'radius', pkg, 'NOTES.md')
    s = io.open(p, encoding='utf-8', errors='surrogateescape').read()
    if sid in s:
        print('skip (already has sid)', pkg)
        return
    add = '\n## 5. 台面结果\n\nsid `%s`：%s\n' % (sid, verdict)
    if '\n## 5. 台面结果' in s:
        head, tail = s.split('\n## 5. 台面结果', 1)
        s = head.rstrip() + '\n' + add
    else:
        s = s.rstrip() + '\n' + add
    io.open(p, 'w', encoding='utf-8', errors='surrogateescape', newline='\n').write(s)
    print('patched', pkg, sid)


for pkg, (sid, v) in VERDICTS.items():
    patch(pkg, sid, v)
