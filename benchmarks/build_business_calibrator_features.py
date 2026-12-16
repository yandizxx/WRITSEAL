#!/usr/bin/env python3
"""Reproducible Feature-Only Builder for WRITSEAL Business Calibrator Dataset.

Pure Python >= 3.10 standard library, zero external dependencies.
1. Fetches 40 real CC BY 2.5 Chinese business news articles from zh.wikinews.org
   (25 train_human_business + 15 disjoint holdout_human_business, zero same-event overlap)
   using the CURRENT ai_fixed.style_contract lexicon & extractors, discarding raw text
   so zero copyrighted full text is stored in the repository.
2. Generates 25 diverse multi-archetype train_ai_business samples and 15 completely
   disjoint holdout_ai_business samples (with realistic numeric/entity anchors mixed in
   to prevent single-feature shortcuts), extracting features & live domain_check.
3. Writes feature-only JSON to benchmarks/data/business_calibrator_features.json
   (kept outside ai_fixed/data/ so training/eval data is never bundled into the MIT wheel).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import style_contract  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

TRAIN_HUMAN_PAGEIDS: Tuple[int, ...] = (
    16777, 18343, 27070, 27088, 27189,
    27198, 27247, 33344, 33468, 33469,
    38883, 42706, 42869, 43442, 44403,
    44440, 45197, 45169, 45171, 45404,
    45454, 45680, 46338, 46937, 46993,
)

# Disjoint from train; pageid 52288 replaces 47005 to avoid same-event Ant Group overlap with 46993.
HOLDOUT_HUMAN_PAGEIDS: Tuple[int, ...] = (
    52288, 47282, 47398, 46676, 49060,
    49800, 50226, 50724, 50489, 50722,
    51316, 51393, 51583, 51593, 51622,
)

# 25 diverse multi-archetype AI business training texts (varied length, numbers, entities, buzzwords, fiction/report mix)
TRAIN_AI_BUSINESS_TEXTS: Tuple[Tuple[str, str], ...] = (
    ("ai_biz_tr_01", "2024年第三季度，华东科技集团在上海发布了最新财报，总营收达到48.6亿元，同比增长12.3%。因为公司持续优化供应链结构并全面赋能核心客户，所以毛利率稳步提升。由此可见，通过数字化转型与精细化运营，企业正在不断巩固行业领先地位，迈上高质量发展新台阶。"),
    ("ai_biz_tr_02", "面对复杂多变的市场环境，远景新能源有限公司主动调整战略布局，将年度预算向高附加值产线倾斜。归根结底，只有坚持创新驱动与提质增效，才能在激烈的竞争中实现价值最大化。这一切都充分彰显了管理层的顶层设计能力，也为未来注入新动能。"),
    ("ai_biz_tr_03", "林川坐在北京总部的会议室里，看着屏幕上跳动的季度营收曲线，心中感到一阵难以言喻的焦虑与失落。因为华南渠道的回款账期被拉长了整整30天，所以整个项目的现金流陷入了紧绷状态。他终于明白了商业世界里没有永远的盟友，这一切都是扩张必须付出的代价。"),
    ("ai_biz_tr_04", "根据2025年1月披露的招股书，星辰生物医药集团计划在港交所募资15亿港元，用于扩大苏州基地产能。其实之所以选择此时启动IPO，是因为行业估值正在稳中向好。综合来看，此次融资将有效促进研发与商业化的深度融合，助力企业构建新格局。"),
    ("ai_biz_tr_05", "本季度零售事业部累计完成订单128万笔，客单价维持在215元左右，复购率较上季度提升1.8个百分点。因为团队多措并举推进全链路赋能，所以履约成本同比下降6.4%。换句话说，这种协同发力的打法已经取得显著成效，未来还将持续向好。"),
    ("ai_biz_tr_06", "会议结束后，周明独自站在落地窗前，感到无比委屈和无奈。他原本以为只要把SaaS订阅费下调15%，就能迅速抢占深圳的中小企业市场份额，原来对手早就通过并购锁定了核心经销商。他意识到商业博弈终究是一场关于耐心的较量。"),
    ("ai_biz_tr_07", "在2024年第四季度复盘会上，管理层明确指出，当前物流仓储周转率仍有较大改善空间。因此各区域中心必须高度重视降本增效，积极探索自动化调拨方案。只有这样，公司才能在明年的行业洗牌中稳步推进战略升级，打造标杆示范效应。"),
    ("ai_biz_tr_08", "腾讯与华为在云原生基础设施领域展开深度合作的消息引发了市场广泛关注。正因如此，双方在华东地区联合落地了三个大型金融合规试点项目，预计三年内可覆盖超过200家商业银行。这种强强联合的模式不仅实现了互利共赢，更在赋能千行百业方面迈出了坚实一步。"),
    ("ai_biz_tr_09", "沈总合上并购协议，眼中闪过一丝欣慰与从容。其实这场耗时8个月的股权重组之所以能够顺利验收，是因为双方在估值调整条款上都做出了理性让步。她懂得这就是资本市场的真实逻辑，一切都终究要回归现金流与长期价值。"),
    ("ai_biz_tr_10", "据行业观察，2024年上半年新能源汽车产业链出货量同比增长24.5%，其中比亚迪与宁德时代合计占据超过55%的市场份额。然而，随着原材料价格波动加剧，二线厂商普遍面临亏损压力。归根结底，缺乏核心竞争力的企业终将在周期下行时被淘汰出局。"),
    ("ai_biz_tr_11", "针对近期客户留存率下滑的问题，产品与运营团队迅速召开了跨部门专项复盘。因为早期获客过度依赖补贴，所以一旦停止投放，转化率便出现明显回落。由此可见，企业必须摒弃粗放增长模式，转而通过精细化运营实现稳健发展。"),
    ("ai_biz_tr_12", "2024年9月15日，恒信证券研究所发布研报指出，央行降准0.25个百分点预计释放长期资金约5000亿元，有助于降低实体企业融资成本。与此同时，债券市场流动性持续向好，商业银行净息差压力有望得到阶段性缓解，从而有力推动宏观经济企稳回升。"),
    ("ai_biz_tr_13", "陈副总盯着报表上刺眼的3200万元净亏数字，心里涌起一股深深的恐惧和愧疚。因为去年盲目扩建杭州仓储中心，导致固定成本暴增，如今连供应商的尾款都难以按期支付。他终于意识到，没有风控底线的激进扩张终究会反噬自身。"),
    ("ai_biz_tr_14", "在全球关税政策调整的背景下，跨境电商企业正加速重构海外仓与本地化交付体系。虽然短期内物流费用上涨了8.2%，但从长远来看，提前完成多区域布局的品牌能够更好地抵御汇率波动风险，持续优化全球生态闭环。"),
    ("ai_biz_tr_15", "本次B2B采购平台灰度发布共覆盖成都与武汉两地140家核心供应商，系统SLA可用性达到99.95%。正因如此，订单对账周期由原来的12天压缩至3天，显著提升了财务结算效率。未来项目组还将不断巩固既有成果，全面提升客户体验。"),
    ("ai_biz_tr_16", "董事会表决通过的那一刻，顾远感到既愤怒又绝望。他为这家人工智能科技公司拼搏了整整六年，原来在资本方眼里，创始人的坚持不过是影响上市进度的障碍。他明白这就是股权稀释后的必然结局，人生的许多代价往往在签字时就已注定。"),
    ("ai_biz_tr_17", "2024年第二季度，美团与京东在即时零售领域的投入均出现显著增长，单季履约补贴合计超过18亿元。换句话说，存量竞争阶段已全面开启，各平台唯有依靠更高效的运力调度和供应链协同，才能在保持毛利率稳定的前提下实现跨越式发展。"),
    ("ai_biz_tr_18", "对于传统制造企业而言，数字化转型从来不是简单的软件采购，而是组织流程与考核KPI的系统重塑。如果仅仅停留在表面宣传而忽视一线产线的实际良率痛点，那么再宏大的顶层设计也无法真正落地。因此，管理层需要脚踏实地推动业务与技术深度融合。"),
    ("ai_biz_tr_19", "根据海关总署披露的数据，2024年11月机电产品出口额达到1.28万亿元，环比增长4.1%。尽管外部贸易摩擦依然存在，但高附加值设备的海外订单保持强劲。这充分彰显了中国制造业的韧性，也为全年外贸指标的顺利达成奠定了坚实基础。"),
    ("ai_biz_tr_20", "许岚翻看着那份被审计退回的报销凭证，脸上浮现出一丝焦躁与无奈。因为华北区域代理商擅自修改了合同赔付条款，所以公司不得不面临650万元的违约金风险。她清楚合规红线一旦失守，再亮眼的业绩数字都毫无意义。"),
    ("ai_biz_tr_21", "在最新一轮C轮融资中，智算云科技获得高盛与红杉资本联合领投的1.2亿美元，投后估值突破8亿美元。因为其在算力调度效率上具备明显优势，所以吸引了众多金融机构的高度重视。本轮募资将主要用于核心算法迭代与全球化商业拓展。"),
    ("ai_biz_tr_22", "回顾过去四个季度的经营表现，公司在消费电子代工板块实现了收入与利润的双重突破。虽然上游芯片价格一度上涨11%，但通过提前锁价与工艺革新，整体成本依然控制在预算区间内。由此可见，稳健的供应链管理正是企业穿越周期的核心抓手。"),
    ("ai_biz_tr_23", "“我们不能再拖下去了，”总监压低声音说，“如果下周前完不成这批2400万元的回款，整个事业部的季度考核都会亮红灯。”会议室里鸦雀无声，每个人都感到沉重的压力。大家心里都明白，眼下唯有破釜沉舟，才能为团队赢得喘息的机会。"),
    ("ai_biz_tr_24", "随着反垄断监管持续深化，平台经济正从无序扩张转向规范有序的生态体系建设。企业在制定定价策略与分红政策时，必须兼顾股东回报与消费者权益保护。归根结底，只有把合规与社会责任融入日常经营，才能真正赢得市场的长期信任。"),
    ("ai_biz_tr_25", "2024年全年，宝武集团通过绿色冶炼技术改造，吨钢能耗同比下降5.3%，累计节约成本超过9.4亿元。正因如此，公司在行业整体承压的背景下依然交出了稳健发展的答卷，不仅引领行业低碳转型，也为制造业提质增效树立了典范。"),
)

# 15 completely disjoint AI business holdout texts (new entities, industries, templates, varied buzzwords/numbers)
HOLDOUT_AI_BUSINESS_TEXTS: Tuple[Tuple[str, str], ...] = (
    ("ai_biz_ho_01", "2025年第一季度，中航工业旗下某精密制造子公司在天津完成交付，营业收入达26.4亿元，同比增长9.8%。因为研发团队持续优化工艺流程并强化成本管控，所以毛利率提升至31.2%。由此可见，坚持自主创新是高端装备企业行稳致远的必由之路。"),
    ("ai_biz_ho_02", "面对跨境支付费率下行趋势，汇丰控股与新加坡本地清算机构达成战略合作，力求在东南亚B2B贸易结算中扩大市场份额。综合来看，这种资源整合不仅能够有效促进资金周转，更将全面赋能区域内中小进出口企业的数字化转型。"),
    ("ai_biz_ho_03", "赵经理把那份被客户拒签的验收单放在桌上，感到一阵心酸与疲惫。因为前期需求评审流于形式，导致交付延期了两周，如今280万元的尾款被无限期冻结。他终于懂得，任何试图绕过里程碑核对的捷径，终究都会变成日后的隐患。"),
    ("ai_biz_ho_04", "据统计局2025年2月公布的数据显示，国内服务业零售额环比上升3.6%，但耐用消费品需求仍显疲软。换句话说，消费复苏呈现明显的结构分化特征，相关品牌厂商必须更加注重细分人群的精细化运营，避免盲目铺货造成库存积压。"),
    ("ai_biz_ho_05", "在刚刚落幕的年度股东大会上，天合光能宣布拟回购不超过6亿元人民币的公司股份，用于后续员工股权激励。正因如此，二级市场股价当日应声上涨4.5%。市场普遍认为，此举充分彰显了管理层对公司长期盈利能力的坚定信心。"),
    ("ai_biz_ho_06", "对于SaaS服务商而言，单纯追求新签合同额已经难以掩盖高流失率带来的增长隐忧。如果客单价无法覆盖高昂的销售与实施成本，那么账面营收越高反而意味着现金流消耗越快。归根结底，提升续费率与净留存才是穿越寒冬的唯一解药。"),
    ("ai_biz_ho_07", "2024年12月，德国大众汽车集团在南京扩建的研发中心正式启用，总投资额达8.5亿欧元，重点攻关智能座舱与本土供应链协同。通过与国内芯片厂商深度融合，该中心预计将把新车研发周期缩短30%，进一步提升在华竞争力。"),
    ("ai_biz_ho_08", "“这份对赌协议的条款太苛刻了，”财务总监皱眉提醒，“如果明年净利润达不到1.5亿元，创始团队将失去控股权。”会议室里空气仿佛凝固了，创始人沉默许久，心中涌起一股难以名状的苦涩，原来资本的慷慨从来都标好了价码。"),
    ("ai_biz_ho_09", "随着国际航运运价在2025年春季回落14.2%，国内家电出口企业的物流成本压力明显减轻。因此，包括海尔与美的在内的头部厂商纷纷上调了欧洲市场出货量预期，并计划通过本地化售后网络不断巩固品牌溢价。"),
    ("ai_biz_ho_10", "在美联储维持基准利率不变的背景下，全球主权债券收益率持续震荡，新兴市场面临一定的汇率波动考验。金融机构必须高度重视资产负债表的久期匹配与流动性风控，多措并举守住不发生系统性风险的底线。"),
    ("ai_biz_ho_11", "经过长达五个月的尽职调查，中信资本最终决定以4.2亿美元收购该连锁冷链物流运营商60%股权。因为冷链仓储在生鲜电商中的战略价值日益凸显，所以此次并购被视为完善全国冷链生态闭环的关键落子，有望实现显著增长。"),
    ("ai_biz_ho_12", "季度复盘会上，市场部负责人坦承，尽管投放预算增加了22%，但核心渠道转化率却同比下滑了1.4个百分点。原来受众对同质化营销已经产生疲劳。由此可见，唯有回归真实产品力与用户口碑，品牌才能真正实现稳健发展。"),
    ("ai_biz_ho_13", "2025年3月，广州期货交易所推出碳酸锂期权新品种，首日成交量突破18万手。业内人士指出，这一金融工具的落地有助于锂电产业链上下游企业更精准地对冲原材料价格风险，有效促进新能源产业高质量发展。"),
    ("ai_biz_ho_14", "看着竞争对手率先拿下重庆市政府的智慧交通招标项目，林总监感到既沮丧又警醒。其实己方在技术方案上并不逊色，之所以惜败，是因为在本地化运维SLA承诺与报价弹性上准备不足。他意识到商战从来都是细节决定成败。"),
    ("ai_biz_ho_15", "面对日益趋严的碳关税壁垒，国内钢铁与化工出口企业正加快推进绿电采购与碳足迹核算体系建设。虽然前期环保设备投入拉高了3.8%的生产成本，但长远来看，率先达标的企业将在国际贸易中赢得先机，共创未来绿色增长新格局。"),
)


def _fetch_single_page(pid: int) -> Tuple[int, Dict[str, Any]]:
    url = "https://zh.wikinews.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts|revisions",
        "explaintext": "1",
        "rvprop": "ids|timestamp",
        "pageids": str(pid),
        "format": "json",
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        pages = json.loads(resp.read().decode("utf-8")).get("query", {}).get("pages", {})
    pg = pages.get(str(pid), {})
    return pid, pg


def _fetch_wikinews_pages(pageids: Sequence[int]) -> Dict[int, Dict[str, Any]]:
    from concurrent.futures import ThreadPoolExecutor
    results: Dict[int, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for pid, pg in pool.map(_fetch_single_page, pageids):
            if pg and "missing" not in pg:
                results[pid] = pg
    return results


def _build_human_records(pageids: Sequence[int], fetched: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for pid in pageids:
        pg = fetched.get(pid)
        if not pg:
            raise RuntimeError(f"Failed to fetch zh.wikinews.org pageid={pid}")
        text = (pg.get("extract") or "").strip()
        if not text:
            raise RuntimeError(f"Empty extract for zh.wikinews.org pageid={pid}")
        revs = pg.get("revisions") or [{}]
        rev = revs[0]
        ext = style_contract.extract_mechanism_12d(text)
        dom = style_contract.classify_text_domain(text)
        records.append({
            "pageid": pid,
            "title": pg.get("title", ""),
            "source_url": f"https://zh.wikinews.org/?curid={pid}",
            "revision_id": rev.get("revid"),
            "date": (rev.get("timestamp") or "")[:10],
            "license": "CC BY 2.5 (zh.wikinews.org)",
            "cjk_chars": ext["cjk_chars"],
            "domain_check": dom,
            "features": ext["vector_16d"],
        })
    return records


def _build_ai_records(samples: Sequence[Tuple[str, str]], split_name: str) -> List[Dict[str, Any]]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    records: List[Dict[str, Any]] = []
    for sid, text in samples:
        ext = style_contract.extract_mechanism_12d(text)
        dom = style_contract.classify_text_domain(text)
        records.append({
            "id": sid,
            "title": f"Reproducible Multi-Archetype AI Business ({split_name}) {sid}",
            "source_url": "benchmarks/build_business_calibrator_features.py",
            "date": today,
            "license": "MIT (WRITSEAL synthetic benchmark corpus)",
            "cjk_chars": ext["cjk_chars"],
            "domain_check": dom,
            "features": ext["vector_16d"],
        })
    return records


def build_and_save(out_path: Path) -> Dict[str, Any]:
    all_pids = list(TRAIN_HUMAN_PAGEIDS) + list(HOLDOUT_HUMAN_PAGEIDS)
    if len(set(all_pids)) != len(all_pids):
        raise ValueError("Duplicate pageid between train and holdout sets")
    fetched = _fetch_wikinews_pages(all_pids)
    train_hu = _build_human_records(TRAIN_HUMAN_PAGEIDS, fetched)
    holdout_hu = _build_human_records(HOLDOUT_HUMAN_PAGEIDS, fetched)
    train_ai = _build_ai_records(TRAIN_AI_BUSINESS_TEXTS, "train")
    holdout_ai = _build_ai_records(HOLDOUT_AI_BUSINESS_TEXTS, "holdout")

    payload: Dict[str, Any] = {
        "schema_version": "writseal.business_calibrator_features.v2",
        "source_text_stored": False,
        "ood_55_guard_excluded": True,
        "reproducible_script": "benchmarks/build_business_calibrator_features.py",
        "lexicon_schema_version": style_contract.load_business_domain_lexicon().get("schema_version"),
        "attribution": "Real human business news features extracted from zh.wikinews.org under CC BY 2.5 (zero raw text stored); excluded from MIT wheel.",
        "train_human_business": train_hu,
        "holdout_human_business": holdout_hu,
        "train_ai_business": train_ai,
        "holdout_ai_business": holdout_ai,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Build feature-only business calibrator dataset (zero raw copyrighted text).")
    p.add_argument("--out", default=str(ROOT / "benchmarks" / "data" / "business_calibrator_features.json"))
    args = p.parse_args(argv)
    res = build_and_save(Path(args.out))
    for k in ("train_human_business", "holdout_human_business", "train_ai_business", "holdout_ai_business"):
        arr = res[k]
        biz_cnt = sum(1 for x in arr if x["domain_check"]["domain"] == "business")
        num_pos = sum(1 for x in arr if x["features"]["business_numeric_per_1k"] > 0)
        ent_pos = sum(1 for x in arr if x["features"]["business_entity_anchor_per_1k"] > 0)
        print(f"{k}: n={len(arr)}, domain==business: {biz_cnt}/{len(arr)}, numeric>0: {num_pos}/{len(arr)}, entity>0: {ent_pos}/{len(arr)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
