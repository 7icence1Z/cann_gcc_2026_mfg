# v264-hahb

`v261-bandedge` 原包，只把标记窗左端从 `3m/10` 改成 `3m/8`
⇒ 标记区 `[3m/8, 2m/5)` = H-A / H-B 唯一活死相反的那一段。

* 预期：`0` ⇒ H-B；`0.0125` ⇒ H-A。
* 门禁：`python tools/pre_submit.py ops/radius/v264-hahb --base ops/radius/v261-bandedge`
* 详见 `NOTES.md`。
