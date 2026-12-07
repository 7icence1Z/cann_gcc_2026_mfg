# -*- coding: utf-8 -*-
"""v2274-c6-diro1锛歚kDir` 琛ヤ竵锛堝唴瀹归敋瀹氾紱5 绫荤紪杈戯紝闆舵彃鍏ュ垎鏀級銆?
缁撴瀯浜嬪疄锛坴2272锛夛細涓夋潯鍐欏洖鑵块兘鏄?`if (kW && kScal) {ROWSCAL} else if (kW) {gST} else {鐩村啓 gO1}`锛?Stage 6 鍙︽湁 `if (kW && kScal) {} else if (kW) {鍘嬪疄}`銆?鈬?kDir 鍙渶钀借繘**鏃㈡湁** `else` 鐩村啓鏀細鎶?`else if (kW)` 鏀舵垚 `else if (kW && !kDir)`锛?骞舵妸鐩村啓闀垮害 `kk8*8` 鏀规垚 `kk*8`锛坄!kW` 鏃?`kk8 == kk` 鈬?閫愬瓧鑺傜瓑浠凤級銆?out0 濉厖鐨?`} else if (kW) { uint64_t nh` 鏄?*鐙珛**涓€瓒熴€佸悆 `u.dd`锛坘Dir 宸蹭粠 gCN 杞藉叆锛夆噿 **涓嶅姩瀹?*銆?"""
import io

P = r'ops\radius\v2274-c6-diro1\op_kernel\radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in src
L = src.split('\n')
st = [x.strip() for x in L]

KBLOCK = [
'    // ===== [v2274 路 DIRO1] `kDir`锛歬%4==0 涓?o1 渚ф棤娲昏穬鍏变韩鍖?鈬?Stage 5 鐩村啓 gO1锛屽厤 gST 寰€杩?=====',
'    //   瀵归綈璐︼細`o1` 鍏冪礌鏄?int64 鈬?琛岄瀛楄妭 `qi*k*8`锛?2 B 钀界洏瑕佹眰 `qi*k*8 % 32 == 0 鈬?qi*k % 4 == 0`銆?,
'    //   `k % 4 == 0` 鏃跺**浠绘剰 qi** 鎴愮珛锛坬i 涔卞簭銆佸鍋堕兘鏃犳墍璋擄級鈬?琛岄澶╃劧瀵归綈锛屾棤闇€涓浆銆?,
'    //   **缁濅笉鍔?`kW` / `rst = ceil8(k)`**锛歚kW` 杩樼 8-lane 琛ヤ綅/鎺╃爜锛堢埗鍖呰銆孭4 22 渚?A==B 澶辫触銆嶏級锛?,
'    //   涓?`nc8 = (cnt+7)&~7` 鍦?`rst == kk` 鏃朵細瓒婅鍐欒剰涓嬩竴鏉℃煡璇紙闈欓粯 WA锛夈€傝繖閲屽彧鎶?**GM 渚?*闀垮害',
'    //   鏀规垚 `kk*8`锛堟湁鏁堝懡涓Ы锛夛紝`[kk, rst)` 鐨勮ˉ浣嶆Ы**涓嶅嚭 UB**锛?-lane 鏈哄櫒鍘熷皝涓嶅姩銆?,
'    //   瀹夊叏闂細o1 骞抽潰閲岃嫢杩樹綇鐫€ H 缁?/ 璁℃暟 / 鏌ヨ骞抽潰锛坄hInO1`/`cnInO1`/`q*InO1`锛夛紝杩欎簺鍏变韩鍖鸿鍒?,
'    //   `syncAll #5` 涔嬪悗鎵嶇畻姝伙紱Stage 5 灏卞啓 o1 浼氳鍏堣窇瀹岀殑鏍歌俯鎺夊悗璺戝畬鐨勬牳浠嶅湪璇荤殑鏁版嵁 鈬?鍥為€€鏃ц矾銆?,
'    const bool kDir = ((a.k & 3) == 0) && (!hInO1) && (!cnInO1) && (!qxInO1) && (!qyInO1)',
'                      && (!qjInO1) && (!kScal);',
]

n_cast = n_tail = n_pcn = n_else = n_len = 0
out = []
for i, line in enumerate(L):
    t = st[i]
    nx = st[i + 1] if i + 1 < len(st) else ''
    pv = L[i - 1] if i > 0 else ''
    new, ins = line, None
    if t.startswith('const uint64_t cnOff = cnInO1'):
        ins = KBLOCK
    elif t == 'if (!kW) {' and nx.startswith('Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8))'):
        new = line.replace('if (!kW) {', 'if ((!kW) || kDir) {', 1); n_cast += 1
    elif t == 'if (kW && (!kScal)) {' and (('SetValue' in nx and 'kk8 - 1' in nx) or nx.startswith('// [v2270] 绌烘煡璇㈣')):
        new = line.replace('(kW && (!kScal))', '(kW && (!kScal) && (!kDir))', 1); n_tail += 1
    elif '!(kW && (!kScal))' in t:
        new = line.replace('!(kW && (!kScal))', '!(kW && (!kScal) && (!kDir))', 1); n_pcn += 1
    elif t == '} else if (kW) {' and not nx.startswith('uint64_t nh'):
        new = line.replace('} else if (kW) {', '} else if (kW && (!kDir)) {', 1); n_else += 1
    elif ('kk8 * 8' in line) and ('DataCopyPad(gO1[' in pv):
        new = line.replace('(uint32_t)(kk8 * 8)', '(uint32_t)(kk * 8)', 1); n_len += 1
    if ins:
        out.extend(ins)
    out.append(new)

assert (n_cast, n_tail, n_pcn, n_else, n_len) == (2, 4, 4, 5, 2), (n_cast, n_tail, n_pcn, n_else, n_len)
s2 = '\n'.join(out)
assert s2.count('kDir') == 17, s2.count('kDir')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)
print('PATCH OK bytes=%d lines=%d kDir=%d cast=%d tail=%d pcn=%d else=%d len=%d'
      % (len(s2.encode('utf-8')), s2.count('\n'), s2.count('kDir'), n_cast, n_tail, n_pcn, n_else, n_len))
