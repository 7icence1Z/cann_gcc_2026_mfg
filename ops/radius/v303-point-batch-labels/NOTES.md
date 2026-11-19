# v303-point-batch-labels

以 v301 为基线。正常 CSR 输入照常走原入口。只有多批路径下，两侧 int64 向量的长度分别等于 N / M，且两侧数值均为非负、单调、末值严格小于各自点数时，才识别为逐点批标签。这组条件排除了题面规定末项等于 N / M 的 CSR。通过对 x 标签二分获得等值区间，保留原来的距离、全局 j==i 剔除、升序 first-K 与定槽输出。没有对应标签时窗口为空。

```text
python -B refs/radius-research/verify_v303_batch_labels.py
python -B tools/pre_submit.py ops/radius/v303-point-batch-labels --base ops/radius/v301-pair-batch-gate --cell closed-attr-global-scan
```

496 次 CSR 执行与 v301 相同，含两个 ptr 长度恰等于点数的无歧义边界。480 次逐点标签对拍全过，其中 316 次旧解析错误。S6 指定格零差，门禁 PASS。Kernel MD5 `22155a3ebde9d8f7f6cca5c7a9341a0f`，其他三份上传源码不变。假设来自上游支持逐点批标签，比赛运行时仍未观测到它。

## §5 判题留档

待提交。
