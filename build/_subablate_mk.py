# -*- coding: utf-8 -*-
"""生成甲批 5 个消融探针包（v394..v398）：从 v373-ntab 整目录复制 + 只打一处补丁。

口径（2026-11-20 23:2x，lead 更正后的门）：
  c4 = fp32 · D=2 · K>=64 · 单批  ⇒ 门必须是 `(!FP16) && (kk >= 64)`。
  `DD == 3 && kk >= 64` 是**旧门**（只命中 c5）⇒ 已在本批全部弃用（见 ABLATION.md 开头）。
  `!FP16` 是编译期模板参数 ⇒ 只改 fp32 臂；fp16 臂（c3/c5/c7）字节不动。

每个包只做两件事：
  A 公共：在 RadiusGridScan 顶部加一行门 `const bool abGate = (!FP16) && (kk >= 64);`
          （这行是 5 个包共同的"门"，不算变量；变量是门内那一段）
  B 唯一改动：门内那一段（见 PKGS 里的 span 规格）

锚点用**行号 + 首尾行文本断言**，不用手抄中文，避免抄错。
本脚本只**新建** ops/radius/v394..v398-*/，不碰任何既有文件；不写 sid（未发）。
用法：python -X utf8 -B build/_subablate_mk.py
"""
import hashlib
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')
KER = os.path.join('op_kernel', 'radius.cpp')

GATE_AFTER = 953          # `const bool canScan = ...` 的 1-based 行号（仅本函数这一条是单空格版）
GATE_TEXT = """    // ===== [v394..v398 消融批] 共同门 = `!FP16 && kk >= 64`（编译期 !FP16 + 运行期 kk）=====
    //   判题 8 格里 fp32 且 K>=64 的**只有 c4**（c1/c7 是 D=3 但 K<64；c6 是 D=2 但 K<64；
    //   c2/c8 是多批、不进本臂）⇒ 本批 5 个包的读数**只改 c4 一格**。
    //   ⚠️ 旧门 `DD == 3 && kk >= 64` 只命中 c5（第 177/178 炮就是这么打空的），本批已全部换掉。
    //   门开时：c4 的 64 个槽按探针语义故意改坏 ⇒ 判题 c4 = WA、c5–c8 显示 Skipped（预期行为）。
    const bool abGate = (!FP16) && (kk >= 64);"""

# 公共空槽语义注记：门开时 qct 保持 0 ⇒ 槽全部由块尾空槽收尾写 (-1,-1)
PKGS = [
    # name, 说明(唯一变量), span(1-based 闭区间) 与替换方式
    ('v394-ab-nohit', '门内跳过整个命中环（GatherMask 之后的标量 `sel.GetValue` + `RadiusPut` 一次都不执行）',
     dict(kind='wrap', a=1183, b=1190, first='for (int64_t r = 0; r < nh && cntq < kk; ++r) {',
          last='}', why="""                // ===== [v394 · ab-nohit] 本包唯一变量：门内**整段跳过命中环** =====
                //   `sel.GetValue(r)`（每命中一次）与 `RadiusPut`（两行标量 GM 写）一次都不执行。
                //   门开时 qct 保持 0、qfl 保持 0 ⇒ remain 不减 ⇒ 分块循环**照旧扫完全部块**（不会提前退出）；
                //   槽位全部由块尾空槽收尾循环写 (-1,-1)。
                //   隔离量 = 「标量命中环 + 每命中取出」的全部时间；c4 若真是 K 槽全满，这个环就是 K 次/查询。
                //   反证条件：读数几乎不变（<1%）⇒ 命中环不是钱（那 1565 µs 在别处，先看 v396/v397）。""")),
    ('v395-ab-nogm', '门内跳过 `CompareScalar` + `GatherMask` + 命中环（只保留 8 条向量原语 + 屏障）',
     dict(kind='wrap', a=1161, b=1192, first='CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);',
          last='if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }', why="""                // ===== [v395 · ab-nogm] 本包唯一变量：门内跳过 `CompareScalar` + `GatherMask` + 命中环 =====
                //   只保留 8 条向量原语 + 屏障，`al` 不变。门开时 qct/qfl 都不动 ⇒ remain 不减 ⇒ 所有块照扫。
                //   隔离量 = 「位压缩 + 压实 + 取出」= 每条查询每块的 2 次 V 屏障 + 1 次 PIPE_ALL 屏障
                //   + CompareScalar(2048 lane) + GatherMask(2048 lane)。
                //   反证条件：读数几乎不变 ⇒ 这条压实链不是钱；读数掉一半 ⇒ 屏障才是钱（v399 分段会放大它）。""")),
    ('v396-ab-noarith', '门内跳过 8 条向量原语（CompareScalar/GatherMask/命中环/空槽收尾照跑）',
     dict(kind='wrap', a=1150, b=1159, first='Adds(d2, c0, -yy0, al);',
          last='}', why="""                // ===== [v396 · ab-noarith] 本包唯一变量：门内跳过 8 条向量原语 =====
                //   其余照跑：CompareScalar / GatherMask / 命中环 / 空槽收尾都在，al 不变。
                //   代价说明：跳过后面 `d2` 里是**同一缓存块上一条查询的真实距离**（UB 不清零）⇒
                //   CompareScalar 得到的命中密度仍是「同一片点云 + 同一个 r」的量级 ⇒ 命中环的工作量
                //   与基线同数量级，不会因为「全命中」把读数撞歪（D=2 时是前 5 条原语）。
                //   反证条件：读数几乎不变 ⇒ 纯向量算术不是钱（0.156 cycle/点 那个 roofline 没被踩到）。""")),
    ('v397-ab-nskip', '门内跳过第一块（`if (nbase == 0) continue;`，写在循环体最前面）',
     dict(kind='after', a=1091, b=1091, first='for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {',
          last='for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {', why="""            // ===== [v397 · ab-nskip] 本包唯一变量：门内**跳过第一块** =====
            //   读数语义（两种互斥、都不模糊）：
            //     ① c4 若 n <= NB(2048) ⇒ 唯一那块被跳 ⇒ 一个点都没扫 ⇒ 全部空槽 ⇒ 时间塔到底（~20-50 µs）；
            //     ② c4 若 n > NB ⇒ 第二块仍有 NB 个点、查询仍能凑满 K ⇒ 时间**几乎不变**（只换了那一块）。
            //   ⇒ 这一发直接裁决「n 是不是 <= 2048」，不需要相信任何间接推论。
            //   ⚠️ 与原始任务书的偏差（已论证）：任务书说「n <= 2048 时应当是 no-op ⇒ 预期 PASS」。
            //      那句在**代码上不可能成立**：跳过唯一一块 = 整段不扫 ⇒ 输出全空 ⇒ 必然与标量链不一致。
            //      反过来，写成 `nbase == 0 && n > NB` 的守卫版虽然能让 29 用例全 PASS，但**读数失去裁决力**：
            //      n > NB 但 K 在第一块内就凑满时，守卫版与「n <= 2048」都读 ~原值 ⇒ 两种情形不可分。
            //      ⇒ 本包保留**字面版**（无守卫），并把「CPU 套件必然多处不一致」登记为预期行为。
            if (abGate && nbase == 0) { continue; }""")),
    ('v398-ab-negctl', '负对照：门内什么都不改，只加一条 volatile 无用变量',
     dict(kind='after', a=1091, b=1091, first='for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {',
          last='for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {', why="""            // ===== [v398 · ab-negctl] 负对照：门内**什么都不改**，只加一条 volatile 无用变量 =====
            //   用途：量化「往 c4 的热路径里多塞一点标量代码」本身值多少 µs（预期 0，噪声垫内），
            //   从而把 v394/v395/v396 的读数扣掉这一项的底噪。
            //   预期：29/29 全 PASS（语义一字未动），c4 读数与今日平行值 1565~1576 相同。
            if (abGate) { volatile int32_t abNegSink = 0; abNegSink = abNegSink + 1; (void)abNegSink; }""")),
]


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()


def main():
    assert os.path.isdir(SRC), SRC
    lp = os.path.join(SRC, KER)
    lines = open(lp, encoding='utf-8', newline='').read().split('\n')
    assert lines[GATE_AFTER - 1].strip().startswith('const bool canScan = (a.r > 0.0f)'), lines[GATE_AFTER - 1]
    print('血统 v373-ntab   md5 %s   %d B   %d 行' % (md5(lp), os.path.getsize(lp), len(lines)))
    for name, var, spec in PKGS:
        dst = os.path.join(ROOT, 'ops', 'radius', name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(SRC, dst)
        assert spec['first'] in lines[spec['a'] - 1], (name, lines[spec['a'] - 1])
        assert spec['last'] in lines[spec['b'] - 1], (name, lines[spec['b'] - 1])
        out = list(lines)
        # A：公共门（放在 canScan 之后）
        out.insert(GATE_AFTER, GATE_TEXT)
        # 行号整体下移 8 行（门 8 行文本）
        shift = GATE_TEXT.count('\n') + 1
        a = spec['a'] + shift
        b = spec['b'] + shift
        if spec['kind'] == 'wrap':
            span = out[a - 1:b]
            body = [('    ' + l) if l.strip() else l for l in span]
            new = spec['why'].split('\n') + ['                if (!abGate) {'] + body + ['                }']
            out = out[:a - 1] + new + out[b:]
        else:  # after
            new = spec['why'].split('\n')
            out = out[:a] + new + out[a:]
        src = '\n'.join(out)
        assert '\r' not in src
        open(os.path.join(dst, KER), 'wb').write(src.encode('utf-8'))
        kp = os.path.join(dst, KER)
        print('%-18s md5 %s  %d B (+%d B)  变量: %s' % (name, md5(kp), os.path.getsize(kp),
                                                        os.path.getsize(kp) - os.path.getsize(lp), var))


if __name__ == '__main__':
    main()
