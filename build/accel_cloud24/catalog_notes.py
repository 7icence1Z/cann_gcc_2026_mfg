from pathlib import Path
import csv
import difflib
import hashlib
import re

root = Path("2_roxy/cloud24_accel")
parents = dict(enumerate([735,735,735,744,747,747,747,750,750,750,753,754,754,754,757,758,756,759,756,756,756,756,756],744))
parents.update({767:756,768:765})
mechanisms = {
    744:"先用标量写完当前缓存行的尾部，再用对齐 DMA 填入其余空槽，避免不同写端争用同一行。",
    745:"最后一个候选包若首次触及该查询，在 UB 构造双行并一次搬出。此前已命中的查询沿用旧路。",
    746:"解除单批格臂的成本门，并配套限制每轮行表到 8192 项。此包有两个差异，c6 的变化不能全归到成本门。",
    747:"为 8192 项 UB 行表增加容量检查，满时从未处理的第一个点继续下一轮。继承 v744 的尾槽传输。",
    748:"二维点按两组轴向位图建倒排，查询所在格取两轴交集，按输入序核对候选。",
    749:"保留 16 项种子，用 int16 向量加法倍增小格 Gather 的偏移表，未改距离阈值。",
    750:"以整块保序压实取代小段压实，消除 c6 高 M 分支的设备异常。独立的 r=.1/.126/2 与两个点数均有正确返回。",
    751:"只移除 armWorth 成本门。稀疏大 M 值得建格，稠密分布的额外开销见 gate 日志。",
    752:"用输出第零行临时存 64 个有序候选表，消费后两次最外层同步隔开覆盖阶段。单批 D2 收益与 D3 的建表成本分别记账。",
    753:"将多批查询限制到相同批号的点区间，全局索引自剔除；缺少对应点批时保留空槽。同时移除历史探针及无关计时分支。",
    755:"点的两轴位图驻 UB，按查询格共享有序候选。云端页边界的独立对拍见 pages.log。",
    756:"将点到盒的距离粗筛替换为各轴区间及掩码交集。硬件使用 uint16 And，最终距离和扫描序保留。",
    757:"二维 AoS 减法、平方、相邻对归约后取掩码并限制批窗。设备归约的输出步长错误，见 batch 日志。",
    758:"把相邻对归约扩展到 D3，用逐点 DataCopyPad 扩宽到对齐块。继承父包的步长错误。",
    759:"修正 PairReduceSum 的 dstRepStride，连续输出的两次 repeat 首地址相距一个半 repeat。D2/D3 的全部调用由 4 改 1。",
    760:"先把每个查询父格分为四个子格，将同一父格候选包按两个轴的带余量中线重新压实；保持各查询的点号升序。",
    761:"小 D3 连续搬入 AoS 数据，用 64 点偏移表 Gather 成四元组，按位掩码排除第四个分量，保留两层相邻对归约。D2 继承 v759。",
    762:"将输入点号连续分片给各核，在分片内计数并稳定写入带半径余量的格倒排。各消费核按分片先后处理点号，输出第零行在第二次全核同步后重建。",
    763:"整行能在本包结束时，用有效下标掩码和自剔除掩码筛去填充项，以 Ascend C 的 float→int64 Cast 形成两行并整行 DMA。多个包之间继续按扫描序累计。",
    764:"小格使用连续点 DMA、向量产生偏移表、按维 Gather、保序压实和 float→int64 双行写回；掩码先去掉首批窗左侧及自索引。",
    765:"将预估盒内点数换算为球内点数，再估计填满 first-K 所要读取的扫描前缀。预计要扫至少 8192 个点时允许建格。该门只选择算法，不参与输出。",
    766:"每 2048 个原始点用原生 Sort 全排序，按某一坐标值为每个查询分箱计算候选有序区间，精确复核后用原始块内点号位图恢复 first-K。分块之间按原始顺序推进。",
    767:"八个父格分别发布带余量的有序点表，128 个细格复用父格候选。在 row0 暂存，两次外层同步后恢复查询号。最终参与设备对照的内核 MD5 为 CC6397131DD81790CDAC03279C631EB8。",
    768:"小二维多批在真实批窗内逐个 2048 点块计算，相邻对归约后清窗外位与自索引，按位序输出。沿用 v765 的单批空间路由。",
}

def get(ver):
    return next(p for p in (Path("ops/radius") if ver==735 else root).glob(f"v{ver}-*") if p.is_dir())

def md5(data):
    return hashlib.md5(data).hexdigest().upper()

def readlog(path):
    raw=path.read_bytes()
    return raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig",errors="replace")

table=list(csv.DictReader((root/"cloud-medians.tsv").open(encoding="utf-8"),delimiter="\t"))
for ver,parent in parents.items():
    if ver==754: continue
    pkg,pp=get(ver),get(parent)
    rel="op_kernel/radius.cpp"
    old,new=(pp/rel).read_bytes(),(pkg/rel).read_bytes()
    for path in ("op_kernel/radius_tiling.h","op_kernel/tiling_key_radius.h","op_host/radius.cpp"):
        assert (pkg/path).read_bytes()==(get(735)/path).read_bytes(),(ver,path)
    delta=difflib.SequenceMatcher(None,old.splitlines(),new.splitlines(),autojunk=False)
    lines=", ".join(f"L{k+1}–{l}" if k<l else f"L{k} 后删除" for tag,i,j,k,l in delta.get_opcodes() if tag!="equal")
    suite=next((p for p in [root/f"{pkg.name}-suite.log",root/"evidence"/f"suite{ver}.log"] if p.exists()),None)
    passes=suite and "RESULT: PASS" in readlog(suite) and "共 29" in readlog(suite)
    out=[f"# {pkg.name}","",f"父包 {pp.name}，内核 MD5 `{md5(old)}`，{len(old)} B。本包 `{md5(new)}`，{len(new)} B。正式判题未发。","",mechanisms[ver],"",f"差异位置为 {rel} {lines}。Host、两个头文件均与 v735 相同，workspace 为零。","",
         f"常设主机对拍 29/29 PASS，原始记录 {suite.relative_to(root)}。" if passes else "常设门禁日志待归档。"]
    out+=["","云端千域云 910B2 自造输入。下表取 r=0.126，同一次作业内每个版本的 40 次事件中位数再求均值。对照列空白表示该作业只跑候选。其余半径及所有失败调用见 evidence。","",
          "|作业|代理输入|候选 µs|对照 µs|","|---|---|---:|---:|"]
    for row in table:
        if not row["source"].startswith(pkg.name+"-") or row["variant"]!=pkg.name or (row["radius"]!="0.126" and not row["fixture"].startswith("visit")): continue
        base=next((x for x in table if x["source"]==row["source"] and x["fixture"]==row["fixture"] and x["variant"]!=pkg.name and x["radius"]==row["radius"]),{})
        out.append(f'|{row["source"]}|{row["fixture"]} r={row["radius"]}|{row["mean_of_medians_us"]}|{base.get("mean_of_medians_us","")}|')
    if out[-1].startswith("|---"): out+=["|无有效对照或另见独立设备对拍|—|—|—|"]
    rawtests=sorted((root/"evidence").glob(f"{pkg.name}-*.txt"))
    for p in rawtests:
        text=readlog(p)
        if not re.search(r"RC=0\s*$",text):
            mm=len(re.findall(r"verify=FAIL",text))
            out+=["",f"{p.name} 的作业未通过，其中有 {mm} 条 verify=FAIL。该作业中的失败调用不能用于提速判断。"]
    if ver<=752: out+=["","继承 v735 的多批扫描。相互重叠的合法批次可能产生跨批邻居，具体反例见 ../views.log。该系不作为符合公开题面的提交候选。"]
    else: out+=["","继承或引入严格批窗。相同语义已在 v754 官方 c2 得到 0.18125；这不是本包的官方读数。"]
    out+=["","[UNVERIFIED] 官方八格时延未知。下一轮判据：先通过独立题面用例，设备同输入对照获益且其它路径无回退，再讨论判题。任一输出错位或设备异常即淘汰该版本。该条作为后续复核标准，不追记为实验前预测。"]
    (pkg/"NOTES.md").write_text("\n".join(out)+"\n",encoding="utf-8")
