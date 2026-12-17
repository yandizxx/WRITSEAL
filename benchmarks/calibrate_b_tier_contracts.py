#!/usr/bin/env python3
"""Reproducible B-Tier Deepening & 16-Foreign-PD Structural Calibration Script.

Pure Python >= 3.10 standard library, zero external dependencies.
1. Extracts language-agnostic structural baselines (sentence_length_cv, dialogue_ratio,
   short_burst_ratio, long_sentence_ratio, exclam_question_per_1k_units) from the 16
   legally sourced public-domain foreign original texts in corpus/ (14 Gutenberg/Wikisource
   English + 2 Aozora Bunko Japanese) and attaches them as `source_pd_structural_baseline`
   with `evidence_subtier = "B1_foreign_pd_structural"` (explicitly marked non-Chinese).
2. Marks the 17 in-copyright authors as `evidence_subtier = "B2_copyright_technique_only"`
   (zero source text stored) and the 3 Chinese PD authors as `A_cn_pd_calibrated`.
3. Enriches all 36 contracts (including all 33 B-tier) with `confusable_neighbors`,
   `differentiation_rule`, and bespoke `directive_templates`, plus discriminating
   mechanism targets to eliminate B-tier centroid collisions.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_fixed import style_contract  # noqa: E402

FOREIGN_PD_CORPUS: Dict[str, Tuple[str, str]] = {
    "简·奥斯汀": ("corpus/03_austen", "en"),
    "艾米莉·勃朗特": ("corpus/04_emily_bronte", "en"),
    "夏洛蒂·勃朗特": ("corpus/05_charlotte_bronte", "en"),
    "托尔斯泰": ("corpus/07_tolstoy", "en"),
    "欧·亨利": ("corpus/14_o_henry", "en"),
    "王尔德": ("corpus/15_oscar_wilde", "en"),
    "狄更斯": ("corpus/16_dickens", "en"),
    "陀思妥耶夫斯基": ("corpus/18_dostoevsky", "en"),
    "马克·吐温": ("corpus/19_mark_twain", "en"),
    "契诃夫": ("corpus/20_chekhov", "en"),
    "爱伦·坡": ("corpus/24_edgar_allan_poe", "en"),
    "芥川龙之介": ("corpus/27_ryunosuke_akutagawa", "ja"),
    "菲茨杰拉德": ("corpus/33_f_scott_fitzgerald", "en"),
    "弗吉尼亚·伍尔夫": ("corpus/34_virginia_woolf", "en"),
}

# All 36 authors: (confusable_neighbors, differentiation_rule, bespoke directive_templates)
AUTHOR_DEEPENING: Dict[str, Tuple[List[str], str, Dict[str, str]]] = {
    "加缪": (
        ["契诃夫", "海明威"],
        "vs契诃夫：剥离温情日常细节，只留曝晒感官与冷淡事实断层；vs海明威：不靠潜台词对白推进，而用第一人称机械白描截断因果。",
        {
            "causal_connector_per_1k_high": "{paras}出现过多因果粘合词（当前{actual}，须≤{target}）：砍掉‘因为/所以/其实’，直接并置光线、热风与动作事实。",
            "emotion_label_per_1k_high": "{paras}出现直白情绪词（当前{actual}，须≤{target}）：删掉心理宣判，改写汗水、眨眼或一声无所谓的应答。",
        },
    ),
    "马尔克斯": (
        ["伊塔洛·卡尔维诺", "曹雪芹"],
        "vs卡尔维诺：用厚重家族宿命预叙与湿热南美物象替代轻盈几何规则推演；长复句内嵌代际时间循环而非清澈寓言清单。",
        {
            "long_sentence_ratio_low": "{paras}长复句占比不足（当前{actual}，须≥{target}）：将相邻碎句熔铸为跨时间层的宿命长句，在句首或句尾预叙后事。",
            "material_color_anchor_per_1k_low": "{paras}实体物象锚点偏薄（当前{actual}，须≥{target}）：补入冰块、铜锈、湿热雨气等笃定日常化的奇观物象。",
        },
    ),
    "简·奥斯汀": (
        ["王尔德", "阿加莎·克里斯蒂"],
        "vs王尔德：反讽藏在礼仪社交辞令与自由间接引语里，不抛孤立警句；vs阿加莎：对话服务于阶层体面与婚姻算计而非破案盘问。",
        {
            "dialogue_ratio_low": "{paras}社交对白占比偏低（当前{actual}，须≥{target}）：把旁白转述改成客厅寒暄、试探与礼貌刺人的交锋。",
            "emotion_label_per_1k_high": "{paras}情绪直白外露（当前{actual}，须≤{target}）：收进礼节性微笑、称呼变化与温和反讽中。",
        },
    ),
    "艾米莉·勃朗特": (
        ["夏洛蒂·勃朗特", "爱伦·坡"],
        "vs夏洛蒂：拒绝理性自省与克制独白，用荒原风雪、粗粝撞击与极高感叹爆发直接撕裂情感；vs爱伦·坡：靠野性外放冲撞而非密室病态神经质。",
        {
            "exclam_question_per_1k_low": "{paras}情感张力偏平（当前{actual}，须≥{target}）：增加逼问、怒叱与荒原狂风意象的剧烈节律反差。",
            "material_color_anchor_per_1k_low": "{paras}荒原冷硬物象不足（当前{actual}，须≥{target}）：补入石墙、泥泞、铁闩、灰暗天光等粗粝质感。",
        },
    ),
    "夏洛蒂·勃朗特": (
        ["艾米莉·勃朗特", "陀思妥耶夫斯基"],
        "vs艾米莉：以克制尊严的道德反击与深长内省独白推进，而非原始野性咆哮；vs陀氏：保持英国庄园伦理秩序与冷静自持，不做歇斯底里群像狂飙。",
        {
            "sentence_length_cv_low": "{paras}句长起伏偏平（当前{actual}，须≥{target}）：用细密内省长句铺垫，再用一句斩钉截铁的尊严宣言短句截断。",
            "causal_connector_per_1k_high": "{paras}因果解释过多（当前{actual}，须≤{target}）：删去说理过渡，让人物在隐忍停顿与直视中亮出底线。",
        },
    ),
    "海明威": (
        ["雷蒙德·钱德勒", "加缪"],
        "vs钱德勒：绝对零修辞零奇峭比喻，不耍俏皮冷幽默；vs加缪：用极简动作链与潜台词对话撑起冰山，而非第一人称存在主义抽离。",
        {
            "metaphor_simile_per_1k_high": "{paras}出现多余明喻（当前{actual}，须≤{target}）：整句砍掉‘仿佛/如同’，只留动词、名词与冰山下的停顿。",
            "short_burst_ratio_low": "{paras}短句连发不足（当前{actual}，须≥{target}）：将复合句拆成干净利落的主谓宾短句链。",
        },
    ),
    "托尔斯泰": (
        ["陀思妥耶夫斯基", "马尔克斯"],
        "vs陀氏：用全知史诗宽镜头、长句层叠与自然光影/身体细节审视人物，而非窄逼密室里的狂热辩论；vs马尔克斯：写实历史厚重感，不做魔幻奇观。",
        {
            "long_sentence_ratio_low": "{paras}史诗长句不足（当前{actual}，须≥{target}）：用递进复句同时包入群体场面、神态微变与客观旁观视角。",
            "exclam_question_per_1k_high": "{paras}感叹问号偏多（当前{actual}，须≤{target}）：压低情绪噪点，用从容克制的史诗陈述句推进。",
        },
    ),
    "卡夫卡": (
        ["伊塔洛·卡尔维诺", "博尔赫斯"],
        "vs卡尔维诺：氛围窒息荒诞且受困于官僚流程与走廊门禁，绝不轻盈明快；vs博尔赫斯：聚焦具体职员在荒谬制度中的徒劳奔走，不做考据书目迷宫。",
        {
            "dialogue_ratio_high": "{paras}对话过多削弱窒息感（当前{actual}，须≤{target}）：压缩闲谈，增加人物独自核对荒谬规则与碰壁的细节。",
            "exclam_question_per_1k_high": "{paras}情绪标点过多（当前{actual}，须≤{target}）：把惊呼改成冷静、公文般一丝不苟的荒诞陈述。",
        },
    ),
    "汪曾祺": (
        ["沈从文", "老舍"],
        "vs沈从文：平视烟火日常与吃食手艺，用简短闲笔与岔路带出清淡幽默，不做湘西山水远景命运抒情；vs老舍：温润淡雅，不靠京味呛口与苦中作乐。",
        {
            "avg_sentence_len_high": "{paras}句长偏长（当前{actual}，须≤{target}）：拆成疏朗干净的短句，留出闲笔与呼吸感。",
            "material_color_anchor_per_1k_low": "{paras}市井物象偏少（当前{actual}，须≥{target}）：补入具体的吃食、器皿、草木或手艺动作。",
        },
    ),
    "鲁迅": (
        ["王小波", "老舍"],
        "vs王小波：冷峻凝练、含蓄古雅词与锋利反讽，不走松弛口语调侃；vs老舍：笔锋如匕首直刺看客麻木，而非市井热络逗趣。",
        {
            "causal_connector_per_1k_high": "{paras}解释性连接词偏多（当前{actual}，须≤{target}）：砍掉解释，用冷峻白描与反讽留白让荒谬自现。",
            "emotion_label_per_1k_high": "{paras}情绪词外露（当前{actual}，须≤{target}）：删掉直白抒情，改写看客神情、冷笑或一声短叹。",
        },
    ),
    "沈从文": (
        ["汪曾祺", "萧红"],
        "vs汪曾祺：拉远山水远景与渡口时间感，让自然风物包裹人物命运哀婉；vs萧红：温润舒缓、克制含蓄，不做破碎直击的底层痛感白描。",
        {
            "material_color_anchor_per_1k_low": "{paras}山水风物锚点偏少（当前{actual}，须≥{target}）：补入水色、渡船、月光、竹影等远景物象。",
            "exclam_question_per_1k_high": "{paras}感叹问号偏密（当前{actual}，须≤{target}）：放缓语调，以平缓抒情陈述句收束。",
        },
    ),
    "金庸": (
        ["古龙", "曹雪芹"],
        "vs古龙：保留章回体厚重铺陈、江湖辈分与招式/局势推演，绝不碎成孤立极短行；vs曹雪芹：以武林大局、侠义抉择与势利交锋为核，而非家族闺阁日常。",
        {
            "classical_archaic_per_1k_low": "{paras}章回半文白韵味不足（当前{actual}，须≥{target}）：融入‘只见/拱手/冷笑/岂料’等自然章回语感。",
            "dialogue_ratio_low": "{paras}江湖交锋对白偏少（当前{actual}，须≥{target}）：把人物试探与立威写进话锋交错里。",
        },
    ),
    "阿西莫夫": (
        ["雷·布拉德伯里", "阿加莎·克里斯蒂"],
        "vs布拉德伯里：零抒情零比喻，纯靠信息差与逻辑推演对话交锋；vs阿加莎：聚焦宏观历史/科学规则推演而非客厅私人动机盘问。",
        {
            "dialogue_ratio_low": "{paras}逻辑推演对话占比偏低（当前{actual}，须≥{target}）：把背景说明改成两人围绕数据与局势的问答推演。",
            "metaphor_simile_per_1k_high": "{paras}修辞比喻过多（当前{actual}，须≤{target}）：删掉诗意比喻，恢复精准冷静的逻辑陈述。",
        },
    ),
    "欧·亨利": (
        ["雷蒙德·钱德勒", "马克·吐温"],
        "vs钱德勒：以城市小人物温情反差与结尾干脆反转收网，不走硬汉冷酷暗黑比喻；vs马克·吐温：结构精巧紧凑，靠情节巧合反转而非乡土口语漫谈。",
        {
            "short_burst_ratio_low": "{paras}轻快短句节奏不足（当前{actual}，须≥{target}）：加快铺垫与反转落点处的短句切换。",
            "action_tail_para_ratio_low": "{paras}段尾说教偏多（当前{actual}，须≥{target}）：把结尾感悟删掉，直接停在反转道具或动作上。",
        },
    ),
    "王尔德": (
        ["简·奥斯汀", "钱钟书"],
        "vs奥斯汀：高频抛掷悖论警句与华丽唯美意象，锋芒外露而非含蓄礼貌；vs钱钟书：偏唯美感官与沙龙悖论，不做中式世俗拆台与典故连珠。",
        {
            "dialogue_ratio_low": "{paras}沙龙机锋对白偏少（当前{actual}，须≥{target}）：把叙述改成针锋相对的悖论式对话交锋。",
            "metaphor_simile_per_1k_low": "{paras}华丽意象比喻不足（当前{actual}，须≥{target}）：补入宝石、丝绒、镜面等唯美比喻与悖论金句。",
        },
    ),
    "狄更斯": (
        ["托尔斯泰", "老舍"],
        "vs托尔斯泰：用夸张漫画式外貌/怪癖特征与雾都街头声色塑造群像，而非冷峻史诗全景；vs老舍：英伦维多利亚繁复长句与戏谑铺陈，非京味短促口语。",
        {
            "material_color_anchor_per_1k_low": "{paras}街头器物与色泽细节不足（当前{actual}，须≥{target}）：补入煤烟、铜扣、账簿、雾气等鲜明物象。",
            "long_sentence_ratio_low": "{paras}铺陈长句偏少（当前{actual}，须≥{target}）：用排比递进长句刻画人物怪癖与街头喧嚣。",
        },
    ),
    "博尔赫斯": (
        ["卡夫卡", "伊塔洛·卡尔维诺"],
        "vs卡夫卡：以冷静伪考证档案、书目异文与镜像对称构建形而上迷宫，无底层职员窒息感；vs卡尔维诺：偏古典博学档案与宿命镜像，非童话轻盈清澈。",
        {
            "dialogue_ratio_high": "{paras}对话过多破坏档案考据感（当前{actual}，须≤{target}）：将口语对话改写为冷静的文献转述与版本对照。",
            "classical_archaic_per_1k_low": "{paras}典雅书面考据腔不足（当前{actual}，须≥{target}）：补入‘未尝/颇有/然则/料想’等克制书面语感。",
        },
    ),
    "陀思妥耶夫斯基": (
        ["托尔斯泰", "夏洛蒂·勃朗特"],
        "vs托尔斯泰：窄逼室内高密度狂热对白、反问拷问与自我拆解，节奏骤急骤缓；vs夏洛蒂：极端灵魂拷问与多声部失控碰撞，绝非克制庄园伦理。",
        {
            "exclam_question_per_1k_low": "{paras}灵魂拷问张力不足（当前{actual}，须≥{target}）：增加逼问、反诘与打断式对白。",
            "dialogue_ratio_low": "{paras}高密度狂热对白偏少（当前{actual}，须≥{target}）：把心理概述改成当面摊牌与互相质询。",
        },
    ),
    "马克·吐温": (
        ["老舍", "欧·亨利"],
        "vs老舍：美式乡土/河岸顽童式夸张吹牛与一本正经的反讽，非京味胡同群像；vs欧·亨利：靠鲜活口语腔调与荒诞讽刺取胜，不依赖机械结尾反转。",
        {
            "colloquial_marker_per_1k_low": "{paras}鲜活口语质感不足（当前{actual}，须≥{target}）：把书面腔改成接地气的反讽大白话与鲜活对话。",
            "dialogue_ratio_low": "{paras}对话占比偏低（当前{actual}，须≥{target}）：让人物在讨价还价与互相调侃中推进剧情。",
        },
    ),
    "契诃夫": (
        ["加缪", "芥川龙之介"],
        "vs加缪：保留人间微小窘迫与克制同情，用日常细节留白而非冷酷抽离；vs芥川：单视角平实白描，不做多证词罗生门与古雅冷峭修辞。",
        {
            "causal_connector_per_1k_high": "{paras}因果解释过多（当前{actual}，须≤{target}）：删去作者解释，只留细微动作与生活原貌。",
            "emotion_label_per_1k_high": "{paras}情绪直白点破（当前{actual}，须≤{target}）：把悲喜藏在擦眼镜、摆齐账本等克制小动作里。",
        },
    ),
    "曹雪芹": (
        ["金庸", "张爱玲"],
        "vs金庸：重家族礼法、服饰陈设与群像机锋暗涌，非江湖武斗大局；vs张爱玲：以半文白章回叙事与繁华盛景下的隐忧为主，非现代都市冷峭比喻。",
        {
            "material_color_anchor_per_1k_low": "{paras}器物服饰细节不足（当前{actual}，须≥{target}）：补入绸缎、茶碗、陈设与色泽描写。",
            "dialogue_ratio_low": "{paras}群像对答偏少（当前{actual}，须≥{target}）：让人物在应酬寒暄与言外之意里亮明立场。",
        },
    ),
    "张爱玲": (
        ["钱钟书", "雷·布拉德伯里"],
        "vs钱钟书：冷艳苍凉物象比喻直指都市男女经济与情感算计，不走学究拆台幽默；vs布拉德伯里：世俗冷峭带刺，绝无温润乡愁抒情。",
        {
            "material_color_anchor_per_1k_low": "{paras}冷艳物象色彩不足（当前{actual}，须≥{target}）：补入旗袍、玻璃、惨白灯光、泛黄旧物等触感锚点。",
            "metaphor_simile_per_1k_low": "{paras}苍凉奇喻不足（当前{actual}，须≥{target}）：用带刺的日常器物比喻替代平淡直述。",
        },
    ),
    "老舍": (
        ["马克·吐温", "汪曾祺"],
        "vs马克·吐温：地道京味市井口语与底层体态细节，苦中作乐；vs汪曾祺：节奏更短促热络、带茶馆对口机锋，而非清淡闲适散文笔调。",
        {
            "colloquial_marker_per_1k_low": "{paras}京味市井口语偏弱（当前{actual}，须≥{target}）：融入‘咱/甭/敢情/讲究/体面’等自然口语节律。",
            "short_burst_ratio_low": "{paras}短促对口节奏不足（当前{actual}，须≥{target}）：把长句切短，增强茶馆群像交锋的利落感。",
        },
    ),
    "爱伦·坡": (
        ["阿加莎·克里斯蒂", "艾米莉·勃朗特"],
        "vs阿加莎：以封闭空间内的病态第一人称神经质独白与感官放大制造惊悚，而非客厅公平线索推理；vs艾米莉：阴郁密闭心理压迫，非荒原野性爆发。",
        {
            "long_sentence_ratio_low": "{paras}幽闭盘旋长句不足（当前{actual}，须≥{target}）：用层层递进的感官长句放大心跳、阴影与逼仄压迫感。",
            "dialogue_ratio_high": "{paras}对话过多削弱第一人称幽闭感（当前{actual}，须≤{target}）：压缩外部对话，聚焦叙述者偏执的感官凝视。",
        },
    ),
    "阿加莎·克里斯蒂": (
        ["阿西莫夫", "爱伦·坡"],
        "vs阿西莫夫：聚焦封闭群像的私人动机、不在场证明与公平线索盘问，而非宏观科学推演；vs爱伦·坡：冷静理性客厅收网，拒绝病态哥特神经质。",
        {
            "dialogue_ratio_low": "{paras}盘问与线索对白偏少（当前{actual}，须≥{target}）：通过多轮问询、时间核对与口供漏洞推进推理。",
            "exclam_question_per_1k_low": "{paras}质询反问节奏偏平（当前{actual}，须≥{target}）：增加关键不在场证明的精准追问。",
        },
    ),
    "太宰治": (
        ["芥川龙之介", "卡夫卡"],
        "vs芥川：第一人称脆弱自嘲、自我剖析与对世人礼节的惶恐，不做冷峻古典多视角解剖；vs卡夫卡：情感自剖与卑微讨好感更强，非冷硬官僚制度寓言。",
        {
            "dialogue_ratio_high": "{paras}外部对话过多（当前{actual}，须≤{target}）：把篇幅还给第一人称的卑微自嘲与内心独白。",
            "long_sentence_ratio_low": "{paras}绵密自剖长句偏少（当前{actual}，须≥{target}）：用转折自嘲的长句写出小心翼翼的心理波动。",
        },
    ),
    "芥川龙之介": (
        ["契诃夫", "太宰治"],
        "vs契诃夫：以冷峭典雅笔触、多视角矛盾证词与人性幽暗解剖为核心，而非平实日常白描；vs太宰治：冷静抽离如手术刀，不做脆弱自怜倾诉。",
        {
            "classical_archaic_per_1k_low": "{paras}冷峭古雅书面质感不足（当前{actual}，须≥{target}）：补入克制典雅的书面语词，拉出冷峻审视距离。",
            "exclam_question_per_1k_low": "{paras}证词疑点与反问张力不足（当前{actual}，须≥{target}）：在多方口供矛盾处留出尖锐质问或悬疑断口。",
        },
    ),
    "雷蒙德·钱德勒": (
        ["海明威", "欧·亨利"],
        "vs海明威：高频使用奇峭反差比喻与倦怠骑士冷幽默，绝非零修辞极简；vs欧·亨利：雨夜霓虹暗角与冷硬派侦探独白，不靠温情巧合反转。",
        {
            "metaphor_simile_per_1k_low": "{paras}冷硬派奇峭比喻不足（当前{actual}，须≥{target}）：补入带都市烟火与反差讽刺的硬汉比喻。",
            "material_color_anchor_per_1k_low": "{paras}雨夜都市暗角物象偏少（当前{actual}，须≥{target}）：补入霓虹、玻璃、烟灰、铁皮等冷硬质感。",
        },
    ),
    "古龙": (
        ["金庸", "海明威"],
        "vs金庸：极短句分行节奏与意境留白对决，绝不铺陈招式拆解；vs海明威：带浪子酒馆机锋与孤绝感叹节奏，非写实硬汉日常动作。",
        {
            "short_burst_ratio_low": "{paras}极短句连发不足（当前{actual}，须≥{target}）：把动作与停顿切成利落短句，保留节奏留白。",
            "exclam_question_per_1k_low": "{paras}浪子机锋问句不足（当前{actual}，须≥{target}）：用简短反问与孤绝断句拉紧对峙气氛。",
        },
    ),
    "雷·布拉德伯里": (
        ["阿西莫夫", "张爱玲"],
        "vs阿西莫夫：温润抒情五感物候与文明乡愁余温，绝非冰冷零修辞推演；vs张爱玲：温暖怀旧与诗意光影，不带世俗冷峭刻薄。",
        {
            "sensory_density_low": "{paras}五感物候密度偏低（当前{actual}，须≥{target}）：补入风声、秋叶、金属余温与气味等诗意感官。",
            "metaphor_simile_per_1k_low": "{paras}抒情诗意比喻不足（当前{actual}，须≥{target}）：用温润光影与季节意象织出科幻乡愁。",
        },
    ),
    "伊塔洛·卡尔维诺": (
        ["马尔克斯", "卡夫卡"],
        "vs马尔克斯：轻盈几何对称、清澈清单推演与规则奇想，绝不湿热厚重宿命；vs卡夫卡：童话般明快精巧的想象，无窒息官僚压迫。",
        {
            "metaphor_simile_per_1k_low": "{paras}轻盈几何奇想比喻不足（当前{actual}，须≥{target}）：补入对称、地图、星象或建筑比例般的清澈比喻。",
            "long_sentence_ratio_high": "{paras}句式过重失去轻盈感（当前{actual}，须≤{target}）：拆成明快对称的短中句清单结构。",
        },
    ),
    "萧红": (
        ["沈从文", "汪曾祺"],
        "vs沈从文：以孩童/底层直击的粗粝物象与破碎感官推进，不走山水远景温润抒情；vs汪曾祺：悲悯粗粝带寒意，非闲适吃食雅趣。",
        {
            "sensory_density_low": "{paras}粗粝感官直觉偏弱（当前{actual}，须≥{target}）：补入寒冷、泥土、炊烟、肢体触觉等贴身感官。",
            "causal_connector_per_1k_high": "{paras}因果连接过多（当前{actual}，须≤{target}）：撤掉逻辑串联，让画面与记忆自然并置。",
        },
    ),
    "菲茨杰拉德": (
        ["简·奥斯汀", "张爱玲"],
        "vs奥斯汀：爵士时代流光溢彩的奢华光影与幻灭余韵，非克制乡绅礼仪反讽；vs张爱玲：带着浪漫憧憬后的华丽陨落感，而非冷酷市井算计。",
        {
            "material_color_anchor_per_1k_low": "{paras}流光奢华色泽锚点不足（当前{actual}，须≥{target}）：补入霓虹、香槟金、月光、丝绸等华丽物象。",
            "metaphor_simile_per_1k_low": "{paras}诗意幻灭比喻不足（当前{actual}，须≥{target}）：用璀璨却易逝的光影比喻托出时代幻灭。",
        },
    ),
    "弗吉尼亚·伍尔夫": (
        ["博尔赫斯", "马尔克斯"],
        "vs博尔赫斯：以钟声/街景触发的意识流长句自由滑移，捕捉瞬间知觉微光，非冷峻书目档案；vs马尔克斯：细腻都市心理时间流，非魔幻家族史诗。",
        {
            "long_sentence_ratio_low": "{paras}意识流绵延长句不足（当前{actual}，须≥{target}）：让感官微光与回忆在同一长句中自然滑移。",
            "material_color_anchor_per_1k_low": "{paras}瞬间知觉物象偏少（当前{actual}，须≥{target}）：补入玻璃反光、钟声、树影与色泽层次。",
        },
    ),
    "王小波": (
        ["鲁迅", "老舍"],
        "vs鲁迅：松弛率真口语＋一本正经推演荒诞逻辑的冷幽默，绝不沉郁古雅；vs老舍：知性反宏大口号拆台，非京味市井群像。",
        {
            "colloquial_marker_per_1k_low": "{paras}率真松弛口语不足（当前{actual}，须≥{target}）：把端着的书面腔改成坦率调侃的大白话。",
            "emotion_label_per_1k_high": "{paras}煽情词偏多（当前{actual}，须≤{target}）：用一本正经的荒诞推演替代抒情说教。",
        },
    ),
    "钱钟书": (
        ["张爱玲", "王尔德"],
        "vs张爱玲：连珠妙喻专刺知识分子虚荣与社交饭局窘态，带世俗机智幽默而非苍凉绝望；vs王尔德：中式世情拆台与贴肉讽刺，绝不堆砌空洞洋典炫学。",
        {
            "metaphor_simile_per_1k_low": "{paras}连珠世俗妙喻不足（当前{actual}，须≥{target}）：用精准带刺的日常类比拆穿人物虚荣。",
            "dialogue_ratio_low": "{paras}饭局社交机锋偏少（当前{actual}，须≥{target}）：让人物在客套吹捧与暗暗拆台的对白里露馅。",
        },
    ),
}

# Discriminating target additions/refinements ONLY for colliding B-tier pairs (never touches A-tier or 老舍/张爱玲/契诃夫/鲁迅/古龙)
TARGET_REFINEMENTS: Dict[str, Dict[str, Dict[str, Any]]] = {
    "芥川龙之介": {
        "classical_archaic_per_1k": {"min": 4.0, "label": "冷峭古雅书面词(/千字)"},
        "exclam_question_per_1k": {"min": 4.5, "label": "证词疑点反问(/千字)"},
    },
    "伊塔洛·卡尔维诺": {
        "metaphor_simile_per_1k": {"min": 3.5, "label": "几何奇想比喻(/千字)"},
        "long_sentence_ratio": {"max": 0.14, "label": "长复句占比"},
        "material_color_anchor_per_1k": {"min": 3.5, "label": "清澈视觉物象(/千字)"},
    },
    "卡夫卡": {
        "long_sentence_ratio": {"min": 0.28, "label": "官僚盘绕长句占比"},
        "metaphor_simile_per_1k": {"max": 1.5, "label": "明喻密度(/千字)"},
    },
    "阿西莫夫": {
        "dialogue_ratio": {"min": 0.45, "label": "逻辑推演对白占比"},
        "material_color_anchor_per_1k": {"max": 1.2, "label": "物象装饰密度(/千字)"},
        "exclam_question_per_1k": {"max": 4.0, "label": "感叹/问号密度(/千字)"},
    },
    "阿加莎·克里斯蒂": {
        "dialogue_ratio": {"min": 0.42, "label": "群像盘问对白占比"},
        "exclam_question_per_1k": {"min": 8.0, "label": "质询反问密度(/千字)"},
    },
    "简·奥斯汀": {
        "dialogue_ratio": {"min": 0.35, "max": 0.58, "label": "社交礼仪对白占比"},
        "long_sentence_ratio": {"min": 0.20, "label": "优雅反讽长句占比"},
        "metaphor_simile_per_1k": {"max": 2.0, "label": "明喻密度(/千字)"},
    },
    "王尔德": {
        "metaphor_simile_per_1k": {"min": 5.0, "label": "华丽悖论比喻(/千字)"},
        "material_color_anchor_per_1k": {"min": 4.5, "label": "唯美器物色彩(/千字)"},
    },
    "欧·亨利": {
        "metaphor_simile_per_1k": {"max": 2.5, "label": "明喻密度(/千字)"},
        "colloquial_marker_per_1k": {"min": 3.0, "label": "市井轻快口语(/千字)"},
    },
    "雷蒙德·钱德勒": {
        "material_color_anchor_per_1k": {"min": 4.5, "label": "雨夜都市暗角物象(/千字)"},
        "metaphor_simile_per_1k": {"min": 5.5, "label": "冷硬奇峭比喻(/千字)"},
    },
    "艾米莉·勃朗特": {
        "exclam_question_per_1k": {"min": 10.0, "label": "荒原爆发感叹问号(/千字)"},
        "material_color_anchor_per_1k": {"min": 5.5, "label": "荒原冷硬物象(/千字)"},
    },
    "夏洛蒂·勃朗特": {
        "long_sentence_ratio": {"min": 0.26, "label": "内省尊严长句占比"},
        "exclam_question_per_1k": {"max": 6.0, "label": "克制情绪标点(/千字)"},
    },
    "陀思妥耶夫斯基": {
        "exclam_question_per_1k": {"min": 11.0, "label": "灵魂拷问感叹问号(/千字)"},
        "dialogue_ratio": {"min": 0.38, "label": "狂热交锋对白占比"},
    },
    "加缪": {
        "avg_sentence_len": {"max": 19.0, "label": "平均句长(字)"},
        "dialogue_ratio": {"max": 0.20, "label": "对白占比"},
    },
    "沈从文": {
        "avg_sentence_len": {"min": 22.0, "max": 34.0, "label": "舒缓抒情句长(字)"},
        "material_color_anchor_per_1k": {"min": 5.5, "label": "湘西山水物象(/千字)"},
        "dialogue_ratio": {"max": 0.25, "label": "对白占比"},
    },
    "汪曾祺": {
        "colloquial_marker_per_1k": {"min": 3.5, "label": "烟火闲笔口语(/千字)"},
        "avg_sentence_len": {"max": 18.0, "label": "疏朗短句均长(字)"},
    },
    "雷·布拉德伯里": {
        "sensory_density": {"min": 2.4, "label": "五感物候密度"},
        "metaphor_simile_per_1k": {"min": 5.0, "label": "诗意乡愁比喻(/千字)"},
        "dialogue_ratio": {"max": 0.25, "label": "对白占比"},
    },
    "博尔赫斯": {
        "classical_archaic_per_1k": {"min": 4.5, "label": "典雅考据书面词(/千字)"},
        "dialogue_ratio": {"max": 0.10, "label": "极低对白占比"},
    },
    "菲茨杰拉德": {
        "material_color_anchor_per_1k": {"min": 6.0, "label": "流光奢华色泽(/千字)"},
        "dialogue_ratio": {"min": 0.25, "label": "宴会交际对白占比"},
        "long_sentence_ratio": {"min": 0.26, "label": "流光抒情长句占比"},
    },
    "马克·吐温": {
        "colloquial_marker_per_1k": {"min": 8.0, "label": "鲜活乡土口语(/千字)"},
        "exclam_question_per_1k": {"min": 5.5, "label": "夸张反讽问叹(/千字)"},
    },
    "太宰治": {
        "exclam_question_per_1k": {"max": 3.5, "label": "克制卑微标点(/千字)"},
        "emotion_label_per_1k": {"min": 2.5, "max": 6.0, "label": "自剖脆弱情绪(/千字)"},
    },
    "弗吉尼亚·伍尔夫": {
        "sensory_density": {"min": 2.3, "label": "知觉微光感官密度"},
        "exclam_question_per_1k": {"max": 3.0, "label": "绵延意识流低问叹(/千字)"},
    },
}


def _extract_foreign_structural_baseline(corpus_dir: Path, lang: str) -> Dict[str, Any]:
    files = sorted(f for f in corpus_dir.glob("*.txt") if not f.name.startswith("zh_pd_"))
    raw = "\n\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in files)
    if lang == "ja":
        sents = [s.strip() for s in re.split(r"[。！？\n]+", raw) if len(re.sub(r"\s+", "", s)) >= 3]
        lens = [len(re.sub(r"\s+", "", s)) for s in sents]
        short_th, long_th = 16, 42
        dlg_chars = sum(len(m) for m in re.findall(r"「[^」]*」", raw))
        total_units = max(len(re.sub(r"\s+", "", raw)), 1)
        eq_cnt = len(re.findall(r"[！？!?]", raw))
    else:
        sents = [s.strip() for s in re.split(r"[.!?\n]+", raw) if len(re.findall(r"[A-Za-z']+", s)) >= 2]
        lens = [len(re.findall(r"[A-Za-z']+", s)) for s in sents]
        short_th, long_th = 10, 28
        dlg_chars = sum(len(m) for m in re.findall(r'"[^"]*"|“[^”]*”', raw))
        total_units = max(len(re.findall(r"[A-Za-z']+", raw)), 1)
        eq_cnt = len(re.findall(r"[!?]", raw))

    mu = statistics.mean(lens) if lens else 0.0
    sd = statistics.pstdev(lens) if len(lens) > 1 else 0.0
    cv = round(sd / mu, 4) if mu > 0 else 0.0
    short_ratio = round(sum(1 for x in lens if x <= short_th) / len(lens), 4) if lens else 0.0
    long_ratio = round(sum(1 for x in lens if x >= long_th) / len(lens), 4) if lens else 0.0
    dlg_ratio = round(min(1.0, dlg_chars / max(len(raw), 1)), 4)
    return {
        "source_lang": lang,
        "corpus_dir": corpus_dir.relative_to(ROOT).as_posix(),
        "file_count": len(files),
        "sentence_count": len(lens),
        "sentence_length_cv": cv,
        "dialogue_ratio": dlg_ratio,
        "short_sentence_ratio": short_ratio,
        "long_sentence_ratio": long_ratio,
        "exclam_question_per_1k_units": round(eq_cnt * 1000.0 / total_units, 2),
        "note": "源语公版原著跨语种结构/节律参考（非中文译本统计指纹）",
    }


def calibrate_and_save(contracts_path: Path) -> Dict[str, Any]:
    bundle = json.loads(contracts_path.read_text(encoding="utf-8"))
    authors = bundle["authors"]
    for name, spec in authors.items():
        tier = spec.get("evidence_tier", "B")
        if tier == "A":
            if spec.get("evidence_subtier") == "A2_pd_translation" and name in FOREIGN_PD_CORPUS:
                rel_dir, lang = FOREIGN_PD_CORPUS[name]
                spec["source_pd_structural_baseline"] = _extract_foreign_structural_baseline(ROOT / rel_dir, lang)
            else:
                spec["evidence_subtier"] = "A_cn_pd_calibrated"
                spec.pop("source_pd_structural_baseline", None)
        elif name in FOREIGN_PD_CORPUS:
            rel_dir, lang = FOREIGN_PD_CORPUS[name]
            spec["evidence_subtier"] = "B1_foreign_pd_structural"
            spec["evidence_tier_label"] = "B1级（16维机制契约 + 源语公版结构参考；无合法中文公版译本指纹）"
            spec["source_pd_structural_baseline"] = _extract_foreign_structural_baseline(ROOT / rel_dir, lang)
        else:
            spec["evidence_subtier"] = "B2_copyright_technique_only"
            spec["evidence_tier_label"] = "B2级（版权保护期内纯技法16维契约，零原文抓取）"
            spec.pop("source_pd_structural_baseline", None)

        if name in AUTHOR_DEEPENING:
            neighbors, diff_rule, dtpl = AUTHOR_DEEPENING[name]
            spec["confusable_neighbors"] = neighbors
            spec["differentiation_rule"] = diff_rule
            spec["directive_templates"] = dtpl

        if name in TARGET_REFINEMENTS and spec.get("evidence_tier") != "A":
            targets = dict(spec.get("mechanism_targets") or {})
            for k, v in TARGET_REFINEMENTS[name].items():
                targets[k] = v
            spec["mechanism_targets"] = targets

    bundle["schema_version"] = "writseal.style_contracts.v2"
    contracts_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return bundle


def main() -> int:
    contracts_path = ROOT / "ai_fixed" / "data" / "style_contracts.json"
    calibrate_and_save(contracts_path)
    style_contract._load_contracts_bundle.cache_clear()
    contracts = style_contract.load_style_contracts()
    names = sorted(contracts.keys())
    centroids = {a: style_contract.contract_target_centroid(a) for a in names}
    pairs = sorted(
        (style_contract.compute_12d_distance(centroids[a], centroids[b]), a, b)
        for i, a in enumerate(names) for b in names[i + 1:]
    )
    subtiers: Dict[str, int] = {}
    for spec in contracts.values():
        st = spec.get("evidence_subtier", "unknown")
        subtiers[st] = subtiers.get(st, 0) + 1
    print("Subtiers:", subtiers)
    print("Closest 10 centroid pairs after B-tier deepening:")
    for d, a, b in pairs[:10]:
        print(f"  {d:.4f}  {a} <-> {b}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
