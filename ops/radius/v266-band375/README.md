# v266-band375

`v264-hahb` 原包，只把窗右端 `2m/5` 改成 `m/2` ⇒ 标记区 `[3m/8, m/2)` = `[0.375E, 0.50E)`（24 槽，宽窗）。

* 预期：**`0`** ⇒ H-B（连续死带）成立；`0.0125` ⇒ H-A；`0.075` ⇒ 两条带假说全错。
* 门禁：`python tools/pre_submit.py ops/radius/v266-band375 --base ops/radius/v264-hahb`
* 详见 `NOTES.md`。
