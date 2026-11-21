# -*- coding: utf-8 -*-
"""收口前的数字对齐：
- NIGHT_REPORT §0 一句话 + §1 表（v529 从未发、05:33:33 实际是 v530；239/239 -> 240/240）
- WATCH.md 的 8 发 / 9 发口径（00:03:31 起算 9 发，v512 起算 8 发）
"""
import io

P = "build/research/night/NIGHT_REPORT_1122.md"
t = io.open(P, encoding="utf-8").read()

old_head = u"""> 一句话：**计算路径今晚走到了头**。两条结构性事实被真机读数钉死（§2 规则本身 + 块壳上限 0.78%），
> 另外两处（`nq` 的系数、c4 是"少查询×多块"还是"多查询×少块"）**目前是自洽推断、尚未分离**（§2 已逐条降级）。
> 当前最好二进制 = **`v528-nodup`（8/8 Pass，衍生均分 22.89）**，
> 历史最高提交分仍是 **`v511-f2cast` 的 24.867**（01:0x 判出，当时 `tbest` 更松）。
> 余下所有能动的钱都在 **devlab（需要人给 host IP）** 后面：写端重排、cube。"""
new_head = u"""> 一句话：**计算路径今晚走到了头**。最好的二进制从头到尾都是 **`v511-f2cast`**（提交时判出 **24.867**，
> 同刻 `tbest` 复算 **24.395**），00:03 之后 8 发**没有一发超越它**。
> 今晚真正换来的是**两条可外推的定律**（热循环「位置上」的代码增长定价 ≈c6 +7.5%；造表单价的封顶值 +0.40 均分）
> 与**四条价格已探到底的线**（遍历段 ≈roofline、饱和快路 = 0、块壳 ≤+0.40、造表向量化 5 发 RE 后封闭）。
> 余下所有能改分的钱都在 **devlab（需要人给 host IP/端口）** 后面：写端 UB→GM `DataCopyPad` 的干净 A/B、cube。

> ⚠️ **`v520-tab2x` 是仪器炮，不是基线**：它故意多造一遍表（源码注释「仪器死槽」），差值就是造表单价
> （c6 +35.66 µs = 8.5%、c3 +5.13 = 7.2%）。引用它当基线会制造假信号（今晚已踩过两次）。"""

assert old_head in t
t = t.replace(old_head, new_head)

old_row22 = u"| 528 | **04:31:08** | `v528-nodup` | 8/8 Pass，**22.89** | = `sure` + `nodup`；**误发**（§3），但成为今晚最值钱的一发 |"
new_row22 = u"| 528 | **04:31:08** | `v528-nodup` | 8/8 Pass，**22.89** | = `sure` + `nodup`；**误发**（§3）⇒ 由此发现 c6 的 +7.7% 悬案 |"
assert old_row22 in t
t = t.replace(old_row22, new_row22)

old_row23 = u"| 529 | 05:33:30 | `v529-nodupallhit` | 待判 | = v528 + 饱和快路（唯一变量 `allhit`）|"
new_row23 = u"| 530 | 05:33:33 | `v530-allhit511` | 8/8 Pass，**24.01** | = `v511` + 饱和快路（+13/−0）⇒ **无饱和 + 布局税定律**（§2.5、`armmap §19`）。`v529` 已建未发、撤档 |"
assert old_row23 in t
t = t.replace(old_row23, new_row23)

t = t.replace(u"`shots_verify` 239/239", u"`shots_verify` 240/240")
t = t.replace(u"额度：今晚用了 9 发，日限 50 ⇒ **余量充足**；相位从 `v528@04:31:07` 重算。",
              u"额度：11-22 已用 **9 发**（v511…v530），日限 50；相位从 `v530@05:33:33` 重算，下一发最早 **06:33:33**。")
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
print("NIGHT_REPORT ok")

W = "build/research/watch/WATCH.md"
w = io.open(W, encoding="utf-8").read()
o1 = u"巡检窗 **00:21 → 05:43，18 轮**，晚间 9 发（v512…v530）全部 8/8 Pass，**惩罚门 0 次**"
n1 = u"巡检窗 **00:21 → 05:43，19 轮**，晚间 **8 发**（v512…v530）全部 8/8 Pass；**含 00:03:31 的 v511 则 11-22 共 9 发**，惩罚门 0 次"
assert o1 in w
w = w.replace(o1, n1)
o2 = u"- **发炮时刻**：v512 00:21:33"
n2 = u"- **发炮时刻**（11-22 共 9 发，含 00:03:31 的 v511）：v511 00:03:31 → v512 00:21:33"
assert o2 in w
w = w.replace(o2, n2)
o3 = u"- **判卷**：8 发全 Pass，**无 CE / 无 WA / 无 RE** ⇒ 惩罚门从未触发"
n3 = u"- **判卷**：11-22 的 **9 发全 Pass**，**无 CE / 无 WA / 无 RE** ⇒ 惩罚门从未触发"
assert o3 in w
w = w.replace(o3, n3)
io.open(W, "w", encoding="utf-8", newline="\n").write(w)
print("WATCH ok")
