import io

p = 'build/overnight/FIRE_1118.md'
s = io.open(p, encoding='utf-8').read()

add = '''
## 6. 发射清单（照抄即可；每炮 5 步，一步不许省）

> 前提：`python tools\\cannjudge.py me` 在本机**已返回 `HTTP 400 invalid user id`**（19:5x 实测），
> 所以**看不到剩余额度**——额度只能从 `submit` 的返回/错误里读。
> 429 两种：`reason=daily_limit` **不烧**（可以换包再试）；`reason=cooldown` **烧**（`AGENTS.md` 教训 8）。
> ⇒ 若第一炮就撞 `daily_limit`，说明重置没生效，**立刻停手**，别连续试探。

计划时间（相邻 ≥ 30 min，留 5 min 余量 ⇒ 实际用 35 min 间隔；9 炮到 04:40 打完，离 09:00 还早）：

| 炮 | 计划时刻 | 包 |
|---|---|---|
| 1 | 00:00 | `v202-faithful` |
| 2 | 00:35 | 按 §1 决定树选（默认 `v207-jmeter`） |
| 3 | 01:10 | 默认 `v208-jmeter-local` |
| 4 | 01:45 | 默认 `v204-emeter-faithful` |
| 5 | 02:20 | 默认 `v209-row0probe` |
| 6 | 02:55 | 默认 `v205-row1local` |
| 7 | 03:30 | 默认 `v206-localboth` |
| 8 | 04:05 | 默认 `v203-equalbatch` |
| 9 | 04:40 | 默认 `v197-mmeter` |

**每炮固定 5 步（PowerShell，逐行）**：

```powershell
$env:PYTHONIOENCODING="utf-8"
cd D:\\cann_gcc_2026_mfg
# 1) 本地门禁（S1/S2/S3/S5 必须 OK；S6 对探针恒 FAIL 属固有，不是违规）
python tools\\pre_submit.py ops/radius/<pkg> --semantics probe
# 2) 提交（--wait 900 会等到出结果）
python tools\\cannjudge.py submit --problem radius --dir ops/radius/<pkg> --wait 900
# 3) 对账（退出码非 0 = 有炮漏记，当场补）
python tools\\shots.py sync
python tools\\shots_verify.py
# 4) 算读数（E 未知时不要填 --E）
python tools\\shotread.py consts
# 5) 把 sid / 用例1(Pass+µs) / 用例2(precision+µs) 写进三处：
#    ops/radius/<pkg>/NOTES.md §5、本文件 §4 表、build/shotlog.tsv（这一步由 shots.py 自动做）
```

**发下一炮之前必须先写下**："这一炮该读出什么才算证实/否证"，以及"相对上一炮唯一变量是哪一行"。
答不出（或要改两件事）就**不许发**（`AGENTS.md` 教训 10）。

**发完立刻做的事**：`python tools\\shotread.py match --p <precision> --E <E>`（`E` 已知时）确认 `matched` 是整数；
若不是整数 ⇒ `E` 错了，**不要**用它做任何换算（教训 9）。
'''

s = s.rstrip('\n') + '\n' + add
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', len(s))
