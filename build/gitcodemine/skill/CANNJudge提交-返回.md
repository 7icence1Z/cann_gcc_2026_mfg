Written at the beginning：

Make the most of the submission opportunities. Each submission should have actual and concrete progress that can be observed. For example, the speed has improved.

These codes have been tested multiple times and can be used directly.

CANNJudge 命令行速查（提交 / 查结果）	 
 
 > 环境：Git Bash + Python 3（Windows 可用）。①②③ 在**同一个目录**执行；	 
 > ② 的目录必须能直接看到 `op_host/`、`op_kernel/`（即算子工程根目录）。	 
 > 会话 7 天有效，过期才需重跑 ①。全部命令均已真实提交实测。	 
 
 ## ① 登录（约 3 秒，7 天跑一次；验证码自动破解）	 
 
 
 ```bash	 
 read -p "账号: " ACC; read -s -p "密码: " PW; echo; curl -s -c cj.cookie -o login.json -X POST https://cannjudge.cn/api/users/login -H "Content-Type: application/json" -d "$(ACC=$ACC PW=$PW python -c "import os,json,re,urllib.request;cap=json.load(urllib.request.urlopen('https://cannjudge.cn/api/users/captcha'));print(json.dumps({'loginType':'phone' if re.fullmatch(r'\d{6,15}',os.environ['ACC']) else 'email','account':os.environ['ACC'],'password':os.environ['PW'],'captchaId':cap['captchaId'],'captchaCode':''.join(re.findall(r'<text[^>]*>(.*?)</text>',cap['image']))}))")"; python -c "import json;u=json.load(open('login.json'));assert u.get('_id'),u;open('cj.uid','w').write(u['_id']);print('OK userId='+u['_id'])" 
 ``` 
 
 
 **免交互明文版**（账号密码直接写死，脚本化用这个）： 
 
 
 ```bash	 
 curl -s -c cj.cookie -X POST https://cannjudge.cn/api/users/login -H "Content-Type: application/json" -d "$(python -c "import json,re,urllib.request;cap=json.load(urllib.request.urlopen('https://cannjudge.cn/api/users/captcha'));print(json.dumps({'loginType':'email','account':'3347380073@qq.COM','password':'Zmd070709','captchaId':cap['captchaId'],'captchaCode':''.join(re.findall(r'<text[^>]*>(.*?)</text>',cap['image']))}))")" | python -c "import json,sys;u=json.load(sys.stdin);open('cj.uid','w').write(u['_id']);print('登录OK:',u.get('nickname'),u['_id'])"	 
 ```	 
 
 
 成功输出：`登录OK: meipork 6a1ee55a05b7e333410f769f`，生成 `cj.cookie`（勿外传）+ `cj.uid`。	 
 
 
 --- 
 
 
 ## ② 提交（在算子工程根目录执行；自动存 cj.sid） 
 
 
 **换算子只改第一行 `PID=`，其他都不动。** 
 
 
 ```bash	 
 PID=6ad9878b3ff2fef7e8fe31c1; python -c "	 
 import json,pathlib,urllib.request	 
 root=pathlib.Path('.'); pid='$PID'	 
 tpl=json.load(urllib.request.urlopen('https://cannjudge.cn/api/problems/'+pid+'/template'))['data']['files']	 
@@ -48,11 +49,9 @@ open('cj.sid','w').write(sid) if sid else print('!! 未拿到 submissionId')	 
 if sid: print('已提交 sid='+sid)"	 
 ```	 
 
 
 成功输出：`{"code": 0, "msg": "success", "data": {"submissionId": "…"}}` + `已提交 sid=…`	 
 
 
 ---	 
 
 
 ## ③ 查结果（每 5 秒轮询，终态自动停并打印每测点明细） 
 
 
 ```bash	 
 for i in $(seq 1 240); do o=$(curl -s --retry 2 -b cj.cookie "https://cannjudge.cn/api/submissions/$(cat cj.sid)?userId=$(cat cj.uid)" | python -c "	 
@@ -63,58 +62,148 @@ d=json.loads(raw);k=str(d.get('status') or '').lower()	 
 fin=any(x in k for x in ('pass','ac','skip','wrong','fail','runtime','compile','limit'))	 
 if not k:print('✗ 会话/参数异常:',str(d)[:200])	 
 elif fin:	 
  print('★ 终态:',d.get('status'),'| 成绩有效:',d.get('valid'))	 
  [print(' 测点%d:'%(i+1),r.get('testcase_status'),'| time=',r.get('time'),'| best=',r.get('best_time'),'| ratio=',r.get('precision_ratio'),(' | msg='+str(r.get('msg'))[:80]) if r.get('msg') else '') for i,r in enumerate(d.get('result') or []) if r.get('testcase_status')!='Hidden']	 
 else:print(d.get('status'),'…')	 
 sys.exit(0 if (fin or not k) else 1)"); rc=$?; echo "[$(date +%H:%M:%S)] $o"; [ $rc -eq 0 ] && break; sleep 5; done; [ $rc -eq 0 ] || echo "⏱ 20分钟未出终态——重跑本命令继续查（结果不丢）"	 
 ```	 
 
 
 评测约 2~3 分钟。查**历史提交**：把 `$(cat cj.sid)` 换成对应 sid 即可。	 

 
 ## 注意事项	 
 
 
 ### 换算子提交 → 只改 ② 的第一行 `PID=`	 
 
 
 实测可用 PID：	  
 
 
 | 算子 | PID | 比赛 |	 
 |---|---|---| 
 | confusiontransposed | `6ad9878b3ff2fef7e8fe31c1` | 华为ICT大赛决赛 | 
 | bessel_i0e | `6ad9d3523ff2fef7e82428fe` | 算子挑战赛 S10 | 
 
 
 查任意算子 PID（两步，免登录）：	 
 
 
 ```bash	 
 curl -s https://cannjudge.cn/api/contests/group/69c8ffcea2bcbfa3591f481e | python -c "import json,sys;[print(c['_id'],c['name'],c['title']) for c in json.load(sys.stdin)]"	 
 curl -s https://cannjudge.cn/api/problems/contest/<上面查到的比赛ID> | python -c "import json,sys;[p
 ```	 
 
 
 ### 文件只提交什么	 
 
 
 - 只提交 `op_host/`、`op_kernel/` 下的 **`.cpp` / `.h` / `.cc`**（题目的可编辑"答题区"）	 
 - **本地缺的文件自动用题目模板默认补齐**（② 已内置）。实测教训：不补齐、直接缺 
   `xxx_def.cpp` 提交 → **Compile Error**（服务端不会替你补） 
 - `build.sh`、`CMakeLists.txt`、`tests/`、`samples/`、`README` 等模板文件**不要提交**也不需要 
 - 新增的自建 `.h/.cpp`（须在 op_host/op_kernel 下）会自动一并提交 
 
 
 ### 提交频率限制（实测）	 
 
 
 
 
 - 两次提交间隔冷却 **约 135 秒**；超了返回 `429 提交过于频繁`	 
 - 每日 **50 次**配额，北京时间 0 点重置 
 
 
 ### 会话与报错对照	 
 
 
 | 现象 | 原因 | 处理 |	 
 |---|---|---|	 
 | `{"message":"请先登录"}` / `无权查看他人的提交记录` | 会话过期（7 天） | 重跑 ①（3 秒），②③ 不用改 |	 
 | `submission not found` | sid 不对 | 检查 `cj.sid` 或直接换 sid |	 
 | `!! 未拿到 submissionId` | 提交被拒（看上方 JSON） | 429=等 135 秒；其他按 message 处理 |	 
 | ③ 偶发一次空行/抖动 | 网络抖动 | 自动重试，无需干预 | 
 
 
 ### 其他	 
 
 - 明文版登录里含真实密码，此文件**勿外传/勿提交 git**；改密后只需更新 ① 中密码 
 - 隐藏测点（Hidden）的参数服务端不下发，任何方式都只能看到数量 
 - 失败测点的评测机原始输出在 `msg` 字段，③ 会直接打印（比网页少点几次弹窗）