#!/usr/bin/env python3
"""v5.9.0 Outline Analysis -> Complementary Style Combo Recommendation System (zero-dependency stdlib)."""

import re
from typing import Dict, List, Optional, Tuple

# 5-dimensional outline feature lexicons (exact user-specified taxonomy)
OUTLINE_DIMENSIONS: Dict[str, Dict[str, List[str]]] = {
    "genre": {
        "悬疑": [
            "悬疑", "失踪", "凶手", "命案", "刑侦", "法医", "卷宗", "档案", "黑幕", "真相", "线索", "追查", "密室", "伪造", "阴谋",
            "律师", "辩护", "嫌疑人", "证据", "刑警", "尸检", "遗嘱", "考古", "古城", "摸金", "古籍", "地下", "离奇", "杀人",
        ],
        "乡土": [
            "乡土", "渡口", "湘西", "村庄", "乡村", "老宅", "田埂", "炊烟", "木船", "集市", "麦田", "山谷", "河港", "县城", "渔村",
            "农村", "留守", "回乡", "老井", "大山", "老街坊", "家乡", "菜谱", "美食", "摆摊", "茶馆", "卫生室", "赤脚医生", "家常菜", "主厨",
        ],
        "都市": [
            "都市", "写字楼", "裁员", "HR", "职场", "会议室", "地铁", "公寓", "租房", "咖啡馆", "加班", "互联网", "创业", "高管", "金融",
            "白领", "外卖", "便利店", "程序员", "大厂", "企业", "董事长", "品牌", "咖啡", "开发商", "拆迁", "民法典", "上市公司", "摆地摊",
            "电竞", "战队", "职业选手", "主播", "直播间", "联赛", "赛场", "影后", "十八线", "事业", "高中", "实验班", "保送", "急诊科", "建筑师", "小城", "教室", "退役",
        ],
        "历史": [
            "历史", "朝廷", "王朝", "漕运", "总督", "嘉靖", "正德", "民国", "战乱", "家谱", "旧县志", "帝国", "军阀", "战争", "科举",
            "晚清", "盛唐", "长安", "宋朝", "汴京", "暴君", "战地", "狙击手", "二战", "弹药", "停火", "国营工厂", "八十年代", "九十年代", "下海", "改革", "史书", "丝路", "海关",
        ],
        "科幻": [
            "科幻", "空间站", "飞船", "量子", "AI", "人工智能", "跃迁", "轨道", "星际", "传感器", "殖民", "算法", "外星", "基因", "未来",
            "星舰", "觉醒", "记忆", "洪水", "淹没", "太阳", "熄灭", "末日", "废土",
        ],
        "武侠": [
            "武侠", "江湖", "镖局", "门派", "掌门", "剑客", "侠客", "魔教", "武林", "截杀", "刀客", "轻功", "师门", "总舵", "盟主",
            "镖师", "金盆洗手", "密信", "三派",
        ],
        "心理": [
            "心理", "愧疚", "执念", "自首", "拷问", "崩溃", "阁楼", "失眠", "窥视", "人格", "忏悔", "罪恶感", "羞耻", "秘密", "幻觉",
            "精神科", "病人", "完美主义", "崩塌", "童年", "分诊", "抉择", "废弃",
        ],
        "家庭": [
            "家庭", "饭桌", "父亲", "母亲", "兄妹", "姐妹", "婆婆", "遗产", "婚姻", "离婚", "赡养", "团圆", "年夜饭", "老家", "子女",
            "三代同堂", "奶奶", "孙子", "抚养权", "屋檐", "手术费", "女儿", "夫妻",
        ],
        "魔幻": [
            "魔幻", "预言", "百年", "雨季", "白蚁", "诅咒", "幽灵", "梦境", "奇观", "神话", "炼金", "古镜", "永生", "奇迹", "宿命",
            "影子", "改写", "穿越", "重生", "三十年前", "电台", "来电", "借阅",
        ],
        "荒诞": [
            "荒诞", "官僚", "表格", "审批", "公章", "城堡", "甲虫", "无休止", "程序", "荒唐", "通知书", "排队", "错判", "体制", "异化",
            "一夜之间", "说真话", "失控", "成真", "互换", "公务员", "流言",
        ],
    },
    "mood": {
        "冷峻": ["冷峻", "克制", "疏离", "冰冷", "零度", "冷眼", "残酷", "冷酷", "麻木", "淡漠", "寒意"],
        "温润": ["温润", "烟火", "恬淡", "松弛", "清淡", "日常", "茶香", "细雨", "草木", "散淡", "清寂", "从容", "菜谱", "家常菜", "茶馆", "人情"],
        "浓烈": ["浓烈", "激烈", "炽热", "撕裂", "疯狂", "窒息", "压迫", "死局", "血腥", "复仇", "恩怨", "风暴", "截杀", "争夺", "崩塌", "失控"],
        "幽默": ["幽默", "讽刺", "毒舌", "反讽", "黑色幽默", "滑稽", "荒唐", "调侃", "打趣", "嘲讽", "戏谑", "反转", "味精", "渣男", "流言"],
        "哲思": ["哲思", "时间", "存在", "宿命", "镜子", "迷宫", "意义", "真理", "文明", "历史规律", "悖论", "命运", "拯救", "值得", "史书", "改写"],
        "颓废": ["颓废", "腐朽", "堕落", "疲惫", "空虚", "倦怠", "腐烂", "萎靡", "沉沦", "纸醉金迷", "虚无", "废弃"],
        "温情": ["温情", "暖意", "体恤", "善意", "救赎", "陪伴", "牵挂", "和解", "相依", "怜悯", "守护", "心疼", "守着", "生路", "重逢", "奔赴"],
    },
    "structure": {
        "线性": ["线性", "顺叙", "一路", "北上", "南下", "逐日", "三天", "从早到晚", "启程", "护送", "展开", "沿途", "冲击"],
        "倒叙": ["倒叙", "回忆", "多年以后", "回望", "二十年", "往事", "旧事", "追忆", "重逢", "翻出", "十年后", "三十年", "童年", "前夜", "回到"],
        "多线": ["多线", "双线", "群像", "交错", "并行", "各方势力", "三方", "暗斗", "全景", "支线", "同时", "分叉", "拉锯"],
        "伪考证": ["伪考证", "笔记", "档案", "县志", "卷宗", "手稿", "书信", "日记", "异文", "考据", "报告", "记录", "尸检", "古籍", "手写信"],
        "对话驱动": ["对话驱动", "对峙", "审讯", "谈判", "辩论", "饭局", "交锋", "逼问", "客厅", "吵架", "舌战", "盘问", "说服", "对话", "辩护", "无线电"],
        "时间循环": ["时间循环", "循环", "重复", "轮回", "七年", "代际", "重演", "停摆", "同一天", "预叙", "世代", "重生", "穿越"],
        "留白": ["留白", "余韵", "未说破", "收束", "戛然而止", "无解", "沉默", "开放结局", "含蓄", "点到为止", "停火", "陌路", "最后一天", "最后一本"],
    },
    "relationship": {
        "权力": ["权力", "上下级", "朝廷", "官僚", "高管", "审查", "控制", "博弈", "压迫", "资本", "总督", "裁员", "黑幕", "继承人", "争夺", "开发商", "暴君", "殖民", "阶层", "名额", "规则", "品牌", "攻守同盟"],
        "情感": ["情感", "恋人", "爱恨", "夫妻", "暗恋", "背叛", "执念", "前任", "婚姻", "痴恋", "纠葛", "相恋", "情侣", "异地恋", "初恋", "情书", "婚礼", "双向奔赴", "民政局", "渣男", "寡妇"],
        "江湖": ["江湖", "帮派", "门派", "侠义", "同门", "恩怨", "义气", "镖局", "对手", "结拜", "武林", "战队", "赛场", "冠军", "对垒"],
        "家庭": ["家庭", "父子", "母女", "兄妹", "家族", "血缘", "代沟", "婆媳", "遗产", "亲情", "老家", "子女", "奶奶", "孙子", "父亲", "母亲", "女儿", "家人"],
        "师徒": ["师徒", "师傅", "徒弟", "导师", "学生", "传人", "师兄", "师姐", "前辈", "学徒", "恩师", "教师", "教室", "教授"],
        "命运": ["命运", "宿命", "时代", "历史洪流", "偶然", "诅咒", "无常", "天命", "劫数", "巧合", "浪潮", "结局", "生路", "崩塌"],
    },
    "pacing": {
        "短篇": ["短篇", "微小说", "单幕", "一幕", "千字", "几百字", "一晚", "一个下午", "一夜", "一周", "七天", "三十天"],
        "中篇": ["中篇", "数万字", "三幕", "数日", "几场戏", "案件", "一年"],
        "长篇章节": ["长篇", "章节", "章回", "跨年", "多年", "几代", "卷", "多场景", "史诗", "连载", "十年", "二十年", "三十年"],
        "快节奏": ["快节奏", "紧凑", "截杀", "逃亡", "连环", "危机", "倒计时", "突袭", "急转", "紧张", "车祸", "失控", "争夺"],
        "慢热": ["慢热", "舒缓", "散淡", "娓娓", "缓缓", "细水长流", "日常", "静谧", "铺陈", "守着", "积压"],
    },
}

DIM_LABELS_CN = {
    "genre": "题材",
    "mood": "情绪基調",
    "structure": "叙事结构",
    "relationship": "人物关系",
    "pacing": "篇幅与节奏",
}

# Strictly the exact 20 public-domain authors (zero roster expansion)
AUTHOR_TRAITS: Dict[str, Dict[str, object]] = {
    "鲁迅": {
        "temp": "cold", "era": "modern", "origin": "cn", "focus": "structure",
        "roles": ["bone", "flavor"],
        "genres": ["都市", "历史", "乡土", "荒诞"], "moods": ["冷峻", "幽默"],
        "structures": ["留白", "线性"], "rels": ["权力", "家庭"], "pacings": ["短篇", "中篇"],
        "strength": "看客围观结构与冷峻白描讽刺",
        "ban": "禁止廉价抒情升华与说教式总结",
        "check": "检查结尾是否用冷硬日常反衬荒凉，不替读者下道德判断",
    },
    "沈从文": {
        "temp": "warm", "era": "modern", "origin": "cn", "focus": "detail",
        "roles": ["flesh", "flavor"],
        "genres": ["乡土", "家庭"], "moods": ["温润", "温情"],
        "structures": ["留白", "线性"], "rels": ["命运", "情感"], "pacings": ["中篇", "慢热"],
        "strength": "湘西山水作命运底色与远景抒情距离",
        "ban": "禁止堆砌甜腻美食或都市俏皮话破坏苍茫感",
        "check": "检查风物描写是否托起人物命运而非单纯装饰",
    },
    "金庸": {
        "temp": "intense", "era": "classic", "origin": "cn", "focus": "structure",
        "roles": ["bone", "flesh"],
        "genres": ["武侠", "历史"], "moods": ["浓烈", "温情"],
        "structures": ["多线", "线性"], "rels": ["江湖", "师徒", "权力"], "pacings": ["长篇章节", "快节奏"],
        "strength": "历史大局嵌套、江湖门派利益网与章回悬念",
        "ban": "禁止空喊「剑气纵横/侠之大者」等武侠皮肤腔",
        "check": "检查冲突是否落在具体门派利益、身世伏笔与招式博弈上",
    },
    "阿西莫夫": {
        "temp": "cold", "era": "modern", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flesh"],
        "genres": ["科幻", "悬疑"], "moods": ["哲思", "冷峻"],
        "structures": ["对话驱动", "伪考证"], "rels": ["权力", "师徒"], "pacings": ["中篇", "快节奏"],
        "strength": "零修辞逻辑推演局与信息差反转对话",
        "ban": "禁止抒情形容词堆砌与脱离逻辑的机械降神",
        "check": "检查每轮对话是否推进新假设或推翻旧前提",
    },
    "艾米莉·勃朗特": {
        "temp": "intense", "era": "classic", "origin": "foreign", "focus": "voice",
        "roles": ["flesh", "flavor"],
        "genres": ["心理", "魔幻"], "moods": ["浓烈", "颓废"],
        "structures": ["倒叙", "多线"], "rels": ["情感", "家庭", "命运"], "pacings": ["长篇章节", "慢热"],
        "strength": "套嵌叙事、荒原天气映照与极端爱恨执念",
        "ban": "禁止现代心理咨询师口吻替人物做情绪归因",
        "check": "检查执念是否通过失控行动与粗粝环境显影",
    },
    "夏洛蒂·勃朗特": {
        "temp": "intense", "era": "classic", "origin": "foreign", "focus": "voice",
        "roles": ["flesh", "flavor"],
        "genres": ["心理", "家庭", "都市"], "moods": ["浓烈", "温情"],
        "structures": ["线性", "对话驱动"], "rels": ["情感", "权力"], "pacings": ["长篇章节", "中篇"],
        "strength": "第一人称尊严自守、炽热内心独白与平等对峙",
        "ban": "禁止软弱讨好式独白或空洞励志口号",
        "check": "检查主角在弱势处境下是否保持锋利清醒的自我边界",
    },
    "欧·亨利": {
        "temp": "warm", "era": "classic", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flavor"],
        "genres": ["都市", "家庭", "悬疑"], "moods": ["幽默", "温情"],
        "structures": ["线性", "留白"], "rels": ["情感", "命运"], "pacings": ["短篇", "快节奏"],
        "strength": "前文草蛇灰线伏笔与尾句温情反转",
        "ban": "禁止无铺垫强行反转或提前剧透机关",
        "check": "检查结局反转的所有关键物件是否在前文自然出现过",
    },
    "马尔克斯": {
        "temp": "warm", "era": "modern", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flesh"],
        "genres": ["魔幻", "历史", "家庭", "乡土"], "moods": ["哲思", "温情"],
        "structures": ["时间循环", "倒叙", "多线"], "rels": ["命运", "家庭"], "pacings": ["长篇章节", "慢热"],
        "strength": "宿命预叙、代际时间循环与把奇观写如日常的笃定语调",
        "ban": "禁止大惊小怪解释超自然现象或滥用「多年以后」空壳句",
        "check": "检查奇异事件是否与具体家务、器物、天气无缝并置",
    },
    "简·奥斯汀": {
        "temp": "warm", "era": "classic", "origin": "foreign", "focus": "voice",
        "roles": ["bone", "flavor"],
        "genres": ["都市", "家庭"], "moods": ["幽默", "温润"],
        "structures": ["对话驱动", "线性"], "rels": ["情感", "家庭", "权力"], "pacings": ["中篇", "慢热"],
        "strength": "客厅礼貌反讽、自由间接引语与体面交锋",
        "ban": "禁止直接破口大骂或堆砌「优雅/体面/礼数」标签词",
        "check": "检查机锋是否藏在客套礼节下，并留出家务/茶歇闲笔",
    },
    "汪曾祺": {
        "temp": "warm", "era": "modern", "origin": "cn", "focus": "detail",
        "roles": ["flesh", "flavor"],
        "genres": ["乡土", "家庭", "都市"], "moods": ["温润", "幽默", "温情"],
        "structures": ["留白", "线性"], "rels": ["家庭", "师徒"], "pacings": ["短篇", "慢热"],
        "strength": "闲笔岔路、吃食手艺考究与巷口平视烟火气",
        "ban": "禁止沉重苦大仇深或刻意拔高乡愁宿命",
        "check": "检查吃食/草木细节是否自带生活趣味且自然收束回主线",
    },
    "王尔德": {
        "temp": "cold", "era": "classic", "origin": "foreign", "focus": "voice",
        "roles": ["flesh", "flavor"],
        "genres": ["都市", "心理"], "moods": ["幽默", "颓废", "哲思"],
        "structures": ["对话驱动"], "rels": ["情感", "权力"], "pacings": ["短篇", "快节奏"],
        "strength": "沙龙悖论警句与华丽反讽机锋",
        "ban": "禁止每句强塞警句（警句密度上限 ≤10/千字）或堆砌香槟水晶词",
        "check": "检查全段是否最多保留 1–2 句真正点睛的悖论，其余留给日常动作",
    },
    "狄更斯": {
        "temp": "warm", "era": "classic", "origin": "foreign", "focus": "detail",
        "roles": ["flesh", "bone"],
        "genres": ["历史", "都市", "家庭", "悬疑"], "moods": ["温情", "幽默"],
        "structures": ["多线", "线性"], "rels": ["权力", "家庭", "命运"], "pacings": ["长篇章节", "中篇"],
        "strength": "底层群像剧场、鲜活小人物口癖与雾都街景质感",
        "ban": "禁止全篇高亢炫技不喘气或扁平脸谱化好人坏人",
        "check": "检查小人物是否自带独立善意/小算盘，并穿插安静街景闲笔",
    },
    "博尔赫斯": {
        "temp": "cold", "era": "modern", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flavor"],
        "genres": ["悬疑", "科幻", "魔幻", "历史"], "moods": ["哲思", "冷峻"],
        "structures": ["伪考证", "时间循环"], "rels": ["命运", "师徒"], "pacings": ["短篇", "中篇"],
        "strength": "伪考证档案框架、镜像对称与书目异文迷宫",
        "ban": "禁止强行堆砌生僻拉丁词却无结构对称逻辑",
        "check": "检查引用档案/版本差异是否真正制造认知翻转",
    },
    "卡夫卡": {
        "temp": "cold", "era": "modern", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flavor"],
        "genres": ["荒诞", "都市", "心理", "悬疑"], "moods": ["冷峻", "颓废", "幽默"],
        "structures": ["线性", "对话驱动"], "rels": ["权力", "家庭"], "pacings": ["短篇", "中篇"],
        "strength": "日常荒诞、精密官僚程序绞杀与无解异化感",
        "ban": "禁止主角歇斯底里咆哮控诉制度（应越荒诞越配合流程）",
        "check": "检查荒诞前提是否以极度冷静的公文/日常口吻推进",
    },
    "加缪": {
        "temp": "cold", "era": "modern", "origin": "foreign", "focus": "voice",
        "roles": ["flavor", "flesh"],
        "genres": ["荒诞", "都市", "心理"], "moods": ["冷峻", "颓废", "哲思"],
        "structures": ["线性", "留白"], "rels": ["命运", "情感"], "pacings": ["短篇", "慢热"],
        "strength": "零度白描、生理感官抽离与荒诞定格收尾",
        "ban": "禁止温情安慰、情感升华或替人物缝合人生意义",
        "check": "检查结尾是否落在无补偿的物理事实（光影/声响/温度）上",
    },
    "海明威": {
        "temp": "cold", "era": "modern", "origin": "foreign", "focus": "voice",
        "roles": ["bone", "flavor", "flesh"],
        "genres": ["武侠", "悬疑", "都市", "历史"], "moods": ["冷峻"],
        "structures": ["对话驱动", "留白"], "rels": ["江湖", "师徒", "命运"], "pacings": ["短篇", "快节奏"],
        "strength": "冰山省略短句、硬朗动作链与潜台词极简对话",
        "ban": "禁止大段内心剖析、华丽形容词与情绪直白标签",
        "check": "检查能否删掉一半心理描写而仅靠动作与短对话撑住张力",
    },
    "托尔斯泰": {
        "temp": "warm", "era": "classic", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flesh"],
        "genres": ["历史", "家庭", "心理"], "moods": ["哲思", "温情", "浓烈"],
        "structures": ["多线", "线性"], "rels": ["命运", "家庭", "权力"], "pacings": ["长篇章节", "慢热"],
        "strength": "宏微双焦对照、跨场景人物网与诚实心理剖析",
        "ban": "禁止用 250 字微缩段硬套宏大叙事或空洞历史口号",
        "check": "检查宏大事件是否落到具体人的靴子、土豆、怀表等微观实感上",
    },
    "陀思妥耶夫斯基": {
        "temp": "intense", "era": "classic", "origin": "foreign", "focus": "structure",
        "roles": ["bone", "flesh"],
        "genres": ["心理", "悬疑", "家庭"], "moods": ["浓烈", "颓废", "哲思"],
        "structures": ["对话驱动", "多线"], "rels": ["权力", "情感", "命运"], "pacings": ["长篇章节", "中篇", "快节奏"],
        "strength": "逼仄闷热空间里的复调对话心理绞杀与灵魂拷问",
        "ban": "禁止无层次的感叹号咆哮体或一上来就摊牌",
        "check": "检查对手戏是否通过试探、兜圈、反问层层勒紧神经",
    },
    "马克·吐温": {
        "temp": "warm", "era": "classic", "origin": "foreign", "focus": "voice",
        "roles": ["flavor", "flesh"],
        "genres": ["乡土", "荒诞", "都市"], "moods": ["幽默", "温润"],
        "structures": ["线性", "对话驱动"], "rels": ["江湖", "权力", "师徒"], "pacings": ["短篇", "中篇", "快节奏"],
        "strength": "草根第一人称口述、一本正经讲荒唐事的反讽幽默",
        "ban": "禁止端着书卷气说教或故意抖现代网络烂梗",
        "check": "检查讽刺是否来自叙述者朴素天真的视角反差",
    },
    "契诃夫": {
        "temp": "cold", "era": "classic", "origin": "foreign", "focus": "voice",
        "roles": ["flavor", "bone"],
        "genres": ["家庭", "都市", "悬疑", "乡土"], "moods": ["温情", "冷峻", "幽默"],
        "structures": ["留白", "对话驱动"], "rels": ["家庭", "情感", "权力"], "pacings": ["短篇", "慢热"],
        "strength": "温和怜悯的平视视角、日常小物细节与「生活继续」留白收束",
        "ban": "禁止居高临下批判小人物或冷硬切断人间温度",
        "check": "检查结尾是否在微涩怅然之后让人物顺着日常惯性继续过下去",
    },
}

NEAR_KIN_RULES: Dict[Tuple[str, str], str] = {
    ("加缪", "契诃夫"): "近亲分工提醒（加缪 + 契诃夫）：加缪只负责局部感官抽离与零度句子硬度，契诃夫负责人物关系的温和怜悯与「生活继续」的日常收束，避免情绪彻底冰封或混成同一种冷。",
    ("沈从文", "汪曾祺"): "近亲分工提醒（沈从文 + 汪曾祺）：沈从文担纲远景山水与命运苍茫底色，汪曾祺专管近景吃食手艺与巷口生活趣味，一远一近分层写，绝不把山水写成菜谱，也不把烟火写成苦情。",
    ("卡夫卡", "陀思妥耶夫斯基"): "近亲分工提醒（卡夫卡 + 陀思妥耶夫斯基）：卡夫卡负责外部荒诞规则与冷静程序框架，陀思妥耶夫斯基负责人物内部心理绞杀与对话逼问，外冷内热不互抢戏。",
    ("简·奥斯汀", "王尔德"): "近亲分工提醒（简·奥斯汀 + 王尔德）：奥斯汀负责客厅礼节棋局与稳健叙事骨架，王尔德只点缀 1–2 句锋利悖论警句，严禁满屏金句压垮人物关系推进。",
    ("艾米莉·勃朗特", "夏洛蒂·勃朗特"): "近亲分工提醒（艾米莉 + 夏洛蒂）：艾米莉负责野性荒原意象与外化执念，夏洛蒂负责清醒理智的自我尊严与内心节制，形成狂烈与自守的对冲。",
}

# 8 existing preset recipes (reusing v5.4.0 golden recipes, now with explicit bone/flesh/flavor roles)
PRESET_COMBOS: List[Dict[str, object]] = [
    {
        "id": "preset_01_lu_xun_x_wang_zengqi",
        "name": "冷烟火（鲁迅骨 + 汪曾祺肉 + 契诃夫味）",
        "source": "预设配方 #1",
        "bone": "鲁迅", "flesh": "汪曾祺", "flavor": "契诃夫",
        "genres": ["家庭", "都市", "乡土"], "moods": ["冷峻", "温润", "温情"],
        "structures": ["留白", "线性"], "rels": ["家庭", "权力"], "pacings": ["短篇", "慢热"],
    },
    {
        "id": "preset_02_jin_yong_x_hemingway",
        "name": "硬派江湖（金庸骨 + 海明威肉 + 鲁迅味）",
        "source": "预设配方 #2",
        "bone": "金庸", "flesh": "海明威", "flavor": "鲁迅",
        "genres": ["武侠", "历史"], "moods": ["浓烈", "冷峻"],
        "structures": ["多线", "线性"], "rels": ["江湖", "师徒", "权力"], "pacings": ["长篇章节", "快节奏"],
    },
    {
        "id": "preset_03_borges_x_dickens",
        "name": "雾考迷宫（博尔赫斯骨 + 狄更斯肉 + 契诃夫味）",
        "source": "预设配方 #3（互补升级）",
        "bone": "博尔赫斯", "flesh": "狄更斯", "flavor": "契诃夫",
        "genres": ["悬疑", "历史"], "moods": ["哲思", "冷峻", "温情"],
        "structures": ["伪考证", "留白"], "rels": ["权力", "命运"], "pacings": ["中篇", "慢热"],
    },
    {
        "id": "preset_04_dostoevsky_x_camus",
        "name": "静默绞杀（陀氏骨 + 汪曾祺/卡夫卡→陀氏骨 + 加缪肉 + 卡夫卡味）",
        "source": "预设配方 #4",
        "bone": "陀思妥耶夫斯基", "flesh": "加缪", "flavor": "卡夫卡",
        "genres": ["心理", "悬疑"], "moods": ["浓烈", "冷峻", "颓废"],
        "structures": ["对话驱动", "倒叙"], "rels": ["情感", "权力"], "pacings": ["中篇", "快节奏"],
    },
    {
        "id": "preset_05_marquez_x_shen_congwen",
        "name": "山水宿命（马尔克斯骨 + 沈从文肉 + 海明威味）",
        "source": "预设配方 #5（互补升级）",
        "bone": "马尔克斯", "flesh": "沈从文", "flavor": "海明威",
        "genres": ["乡土", "魔幻", "历史"], "moods": ["哲思", "温润", "温情"],
        "structures": ["时间循环", "倒叙", "留白"], "rels": ["命运", "家庭"], "pacings": ["长篇章节", "慢热"],
    },
    {
        "id": "preset_06_austen_x_oscar_wilde",
        "name": "毒舌客厅（奥斯汀骨 + 王尔德肉 + 欧·亨利味）",
        "source": "预设配方 #6",
        "bone": "简·奥斯汀", "flesh": "王尔德", "flavor": "欧·亨利",
        "genres": ["都市", "家庭"], "moods": ["幽默", "颓废"],
        "structures": ["对话驱动", "线性"], "rels": ["情感", "权力", "家庭"], "pacings": ["短篇", "中篇", "快节奏"],
    },
    {
        "id": "preset_07_kafka_x_asimov",
        "name": "程序迷宫（卡夫卡骨 + 阿西莫夫肉 + 马克·吐温味）",
        "source": "预设配方 #7（互补升级）",
        "bone": "卡夫卡", "flesh": "阿西莫夫", "flavor": "马克·吐温",
        "genres": ["科幻", "荒诞", "都市"], "moods": ["冷峻", "幽默", "哲思"],
        "structures": ["伪考证", "对话驱动", "线性"], "rels": ["权力", "命运"], "pacings": ["中篇", "短篇", "快节奏"],
    },
    {
        "id": "preset_08_o_henry_x_dickens",
        "name": "雾都翻盘（欧·亨利骨 + 狄更斯肉 + 鲁迅味）",
        "source": "预设配方 #8（互补升级）",
        "bone": "欧·亨利", "flesh": "狄更斯", "flavor": "鲁迅",
        "genres": ["都市", "家庭", "历史"], "moods": ["幽默", "温情", "冷峻"],
        "structures": ["线性", "多线"], "rels": ["家庭", "命运", "权力"], "pacings": ["短篇", "中篇", "快节奏"],
    },
]
# Fix display name for preset #4 cleanly
PRESET_COMBOS[3]["name"] = "静默绞杀（陀思妥耶夫斯基骨 + 加缪肉 + 卡夫卡味）"



# v6.2.0: 20-author legal style-layer exemption table & bottom-line arbitration
# Iron rule: ONLY style layers may be exempted; bottom-line layer (AI clichés / theme over-explanation) has ZERO exemptions.
BOTTOM_LINE_NON_EXEMPT = "底线层不可豁免（禁 AI 套话、禁主题解释说教、禁强行和解闭环）"

AUTHOR_EXEMPTIONS: Dict[str, Dict[str, str]] = {
    "鲁迅": {
        "exempt_layer": "韵律语体层（半文言/冷峻书面词）",
        "reason": "民国冷峻白描与杂文式精准讽刺允许半文言虚词与冷僻精准字，不强求现代口语通俗度",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "沈从文": {
        "exempt_layer": "句法层（长舒缓流水句与地方语序）",
        "reason": "湘西山水远景允许较长舒缓句式与方言感节奏，不强求快节奏短句断奏",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "金庸": {
        "exempt_layer": "句法层与语体层（章回半文言与古典语序）",
        "reason": "武侠章回体允许古典语序、文言成语与四字格武学节奏，豁免现代口语化约束",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "阿西莫夫": {
        "exempt_layer": "韵律语体层（科技术语与逻辑推导连词）",
        "reason": "硬科幻逻辑辩论允许科学术语与必要条件推导词（若/则），不视为公文混档",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "艾米莉·勃朗特": {
        "exempt_layer": "词汇统计层（高烈度自然意象词）",
        "reason": "哥特荒原与极端执念允许高烈度天气/地质描写词，但须落于具体动作",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "夏洛蒂·勃朗特": {
        "exempt_layer": "句法层（第一人称长独白句式）",
        "reason": "自守式内心独白允许局部长句层递与反问排比，但不可滑向空洞抒情",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "欧·亨利": {
        "exempt_layer": "韵律语体层（俏皮反讽与书面戏谑混搭）",
        "reason": "喜剧反讽允许故意用正式大词写市井小事制造反差幽默（属有意跨档，非无意识混档）",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "马尔克斯": {
        "exempt_layer": "句法层（长复句与时间回环句式）",
        "reason": "魔幻现实主义允许超长绵密流水句与多代预叙，豁免短句均值约束",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "简·奥斯汀": {
        "exempt_layer": "韵律语体层（客厅体面书面语与自由间接引语）",
        "reason": "社交反讽依赖礼貌书面辞令包裹锋芒，豁免纯市井口语要求",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "汪曾祺": {
        "exempt_layer": "叙事结构层（闲笔岔路与散文化松弛）",
        "reason": "允许吃食/草木闲笔短暂停留不急于推进强冲突，但收尾仍须克制不点破主题",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "王尔德": {
        "exempt_layer": "词汇统计层与语体层（沙龙警句与华丽修辞）",
        "reason": "允许每千字 1–2 句高密度悖论警句与精致审美词，仍受松弛感警句上限约束",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "狄更斯": {
        "exempt_layer": "句法层与词汇层（群像铺陈与夸张口癖）",
        "reason": "雾都剧场式描写允许长定语铺陈与鲜明小人物口癖，不强求极简删削",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "博尔赫斯": {
        "exempt_layer": "词汇统计层与语体层（伪学术档案词与生僻典故）",
        "reason": "伪考证迷宫文体允许书目/哲学/拉丁典故类低频高笔画词，豁免常用字占比惩罚",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "卡夫卡": {
        "exempt_layer": "韵律语体层（故意冷酷的公文程序腔）",
        "reason": "官僚异化题材允许有意使用公文/表格/审批术语反衬荒诞，但禁止无意义抽象套话",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "加缪": {
        "exempt_layer": "句法层（极短单句断奏，不强求长流水句）",
        "reason": "零度白描允许连续短句平铺物理事实，不强求句长大幅波动",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "海明威": {
        "exempt_layer": "句法层（极简并列短句与对话留白）",
        "reason": "冰山原则允许极简主谓动作短句与大量无标签对话，不强求复杂话题链",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "托尔斯泰": {
        "exempt_layer": "句法层（宏微对照复句与多视角长段）",
        "reason": "全景现实主义允许长句嵌套心理与社会细节，但必须锚定具体物感",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "陀思妥耶夫斯基": {
        "exempt_layer": "句法层与语体层（急促复调长对话与反复追问）",
        "reason": "心理拷问场景允许角色在对话中密集反问与逻辑纠缠，不视为翻译腔连词堆砌",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "马克·吐温": {
        "exempt_layer": "韵律语体层（俚语口语与夸张反讽）",
        "reason": "允许高密度民间口语、插科打诨与粗粝比喻，豁免雅致书面要求",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
    "契诃夫": {
        "exempt_layer": "叙事结构层（零戏剧高潮的日常切片）",
        "reason": "允许弱情节微澜与开放留白，不强求强反转或大冲突，但严禁结尾说教",
        "non_exempt": BOTTOM_LINE_NON_EXEMPT,
    },
}


def get_combo_exemption_notes(bone: str, flesh: str, flavor: str) -> List[str]:
    notes: List[str] = []
    for role_cn, author in (("骨", bone), ("肉", flesh), ("味", flavor)):
        ex = AUTHOR_EXEMPTIONS[author]
        notes.append(f"[{role_cn}·{author}] 可豁免：{ex['exempt_layer']}（{ex['reason']}）；不可豁免：{ex['non_exempt']}")
    return notes


def _extract_clause_quote(text: str, keyword: str, max_len: int = 26) -> str:
    """Return a clean verbatim plot-clause substring from text containing keyword (skipping leading 'XX大纲：' headers)."""
    body_start = 0
    head_m = re.match(r"^[^。！？!?\n]{0,18}大纲[：:]\s*", text)
    if head_m:
        body_start = head_m.end()
    idx = text.find(keyword, body_start) if keyword else -1
    if idx == -1 and keyword:
        idx = text.find(keyword)
    if idx == -1:
        body = text[body_start:] or text
        clauses = [c.strip() for c in re.split(r"[。！？!?；;，,\n]+", body) if len(c.strip()) >= 6]
        return (clauses[0][:max_len] if clauses else body[:max_len]).strip()
    seps = "。！？!?；;，,：:\n"
    l = idx
    while l > 0 and text[l - 1] not in seps and (idx - l) < 12:
        l -= 1
    r = idx + len(keyword)
    while r < len(text) and text[r] not in seps and (r - l) < max_len:
        r += 1
    return text[l:r].strip()


IMPLICIT_MOOD_RULES: List[Tuple[str, List[str]]] = [
    ("哲思", ["分诊", "抉择", "手术费", "熄灭", "记忆", "时间", "历史", "下海", "年代", "改写", "存活"]),
    ("温情", ["手术费", "女儿", "父亲", "母亲", "老人", "教室", "冠军", "战队", "下海", "夫妻", "家常菜", "重逢"]),
    ("幽默", ["战队", "联赛", "冠军", "摆地摊", "上市公司", "测试", "相亲", "流言", "互换"]),
    ("冷峻", ["车祸", "分诊", "命案", "尸检", "凶手", "停火", "狙击手", "遗嘱"]),
]


def _split_stage_clause(text: str) -> str:
    """Return the title + opening main-stage clause (before the first comma/period/semicolon)."""
    head_m = re.match(r"^[^。！？!?\n]{0,18}大纲[：:]\s*", text)
    prefix = head_m.group(0) if head_m else ""
    body = text[len(prefix):] if prefix else text
    m = re.split(r"[，,。！？!?；;\n]", body, maxsplit=1)
    return prefix + (m[0] if m else body)


def extract_outline_features(text: str) -> Dict[str, List[Dict[str, object]]]:
    """Extract 5-dimensional outline features with two-layer (main-stage vs secondary-clause)
    syntactic weighting and implicit mood inference."""
    stage_clause = _split_stage_clause(text)
    head_m = re.match(r"^[^。！？!?\n]{0,18}大纲[：:]\s*", text)
    bstart = head_m.end() if head_m else 0

    hits: Dict[str, List[Dict[str, object]]] = {}
    for dim, labels in OUTLINE_DIMENSIONS.items():
        dim_list = []
        for label, kws in labels.items():
            matched = [kw for kw in kws if kw in text]
            if matched:
                if dim == "genre":
                    weighted = sum(2.0 if kw in stage_clause else 1.0 for kw in matched)
                else:
                    weighted = float(len(matched))
                stage_kw = next((kw for kw in matched if kw in stage_clause and text.find(kw, bstart) != -1), None)
                body_kw = stage_kw or next((kw for kw in matched if text.find(kw, bstart) != -1), matched[0])
                quote = _extract_clause_quote(text, body_kw)
                dim_list.append({
                    "label": label,
                    "keywords": matched[:4],
                    "count": len(matched),
                    "weight": weighted,
                    "quote": quote,
                })
        dim_list.sort(key=lambda x: (-float(x["weight"]), -int(x["count"]), str(x["label"])))
        hits[dim] = dim_list

    if not hits["mood"]:
        inferred_moods = []
        for m_label, cues in IMPLICIT_MOOD_RULES:
            c_hits = [c for c in cues if c in text]
            if c_hits:
                quote = _extract_clause_quote(text, c_hits[0])
                inferred_moods.append({
                    "label": m_label,
                    "keywords": [f"隐含推断:{c}" for c in c_hits[:2]],
                    "count": len(c_hits),
                    "weight": float(len(c_hits)),
                    "quote": quote,
                })
        inferred_moods.sort(key=lambda x: (-int(x["count"]), str(x["label"])))
        hits["mood"] = inferred_moods[:2]

    if not hits["pacing"]:
        n = len(re.sub(r"\s+", "", text))
        inferred = "短篇" if n < 120 else ("中篇" if n < 240 else "长篇章节")
        first_clause = _extract_clause_quote(text, "")
        hits["pacing"].append({"label": inferred, "keywords": [f"大纲{n}字推断"], "count": 1, "weight": 1.0, "quote": first_clause})
    return hits


def check_complementarity(bone: str, flesh: str, flavor: str) -> Dict[str, object]:
    """Strictly validate complementarity of a 3-author (bone/flesh/flavor) combo.
    Rejects duplicates, same-temperature stacking (3-cold / 3-warm / 3-intense), or single-focus stacking."""
    triple = (bone, flesh, flavor)
    if len(set(triple)) < 3:
        return {"valid": False, "axes": [], "reject_reason": "存在重复作家，无法构成三位分工"}
    for a in triple:
        if a not in AUTHOR_TRAITS:
            return {"valid": False, "axes": [], "reject_reason": f"未知作家不在 20 位公版名单内：{a}"}

    temps = [str(AUTHOR_TRAITS[a]["temp"]) for a in triple]
    eras = [str(AUTHOR_TRAITS[a]["era"]) for a in triple]
    origins = [str(AUTHOR_TRAITS[a]["origin"]) for a in triple]
    focuses = [str(AUTHOR_TRAITS[a]["focus"]) for a in triple]

    if len(set(temps)) == 1:
        t_cn = {"cold": "三冷", "warm": "三暖", "intense": "三浓烈"}[temps[0]]
        return {"valid": False, "axes": [], "reject_reason": f"同象限堆叠被拒（{t_cn}：{' + '.join(triple)}）"}

    if len(set(focuses)) == 1:
        return {"valid": False, "axes": [], "reject_reason": f"同功能堆叠被拒（三位均偏向 {focuses[0]}）"}

    axes: List[str] = []
    if "cold" in temps and ("warm" in temps or "intense" in temps):
        axes.append("冷+暖/热温差互补")
    elif "warm" in temps and "intense" in temps:
        axes.append("温润+浓烈张力互补")
    if "structure" in focuses and ("detail" in focuses or "voice" in focuses):
        axes.append("结构+细节/腔调分工")
    if len(set(eras)) > 1:
        axes.append("古典+现代跨代互补")
    if len(set(origins)) > 1:
        axes.append("中+外语感互补")

    if len(axes) < 2:
        return {"valid": False, "axes": axes, "reject_reason": f"互补维度不足（仅命中 {len(axes)} 项，需 ≥2 项）"}

    return {"valid": True, "axes": axes, "reject_reason": ""}


def detect_near_kin_notes(bone: str, flesh: str, flavor: str) -> List[str]:
    """Return explicit anti-bleed division notes if any near-kin pair co-occurs in the combo."""
    s = {bone, flesh, flavor}
    notes: List[str] = []
    for (a, b), msg in NEAR_KIN_RULES.items():
        if a in s and b in s:
            notes.append(msg)
    return notes


def _apply_bone_structural_gates(
    author: str,
    tr: Dict[str, object],
    features: Dict[str, List[Dict[str, object]]],
    text: str,
) -> float:
    adj = 0.0
    hit_genres = {str(x["label"]) for x in features.get("genre", [])}
    hit_structs = {str(x["label"]) for x in features.get("structure", [])}
    hit_rels = {str(x["label"]) for x in features.get("relationship", [])}
    hit_moods = {str(x["label"]) for x in features.get("mood", [])}

    if author == "卡夫卡" and "荒诞" not in hit_genres:
        adj -= 16.0
    if author == "博尔赫斯" and not (hit_genres & {"悬疑", "科幻", "魔幻", "荒诞"} or hit_structs & {"伪考证", "时间循环"}):
        adj -= 16.0
    if author == "海明威" and any(k in text for k in ("战争", "战地", "狙击", "二战", "停火", "弹药", "前线", "战场", "战队", "联赛", "赛场")):
        adj += 14.0
    if author == "陀思妥耶夫斯基" and not (
        hit_genres & {"心理", "家庭"} or "对话驱动" in hit_structs or hit_rels & {"心理", "情感", "权力", "家庭"}
    ):
        adj -= 12.0
    if hit_genres and not (hit_genres & set(tr["genres"])):
        adj -= 12.0
    if "都市" in hit_genres and "权力" in hit_rels and "荒诞" not in hit_genres:
        if author in ("狄更斯", "简·奥斯汀", "欧·亨利"):
            adj += 8.0
        elif author == "契诃夫" and "浓烈" in hit_moods:
            adj -= 6.0
    if "悬疑" in hit_genres and "对话驱动" in hit_structs and author in ("阿西莫夫", "陀思妥耶夫斯基"):
        adj += 6.0
    return adj


def _apply_social_and_register_calibration(
    author: str,
    features: Dict[str, List[Dict[str, object]]],
    text: str,
    role_hint: Optional[str],
    is_modern_era: bool,
) -> float:
    adj = 0.0
    hit_moods_all = {str(x["label"]) for x in features.get("mood", [])}
    hit_rels_all = {str(x["label"]) for x in features.get("relationship", [])}
    if author in ("汪曾祺", "沈从文") and "权力" in hit_rels_all and "浓烈" in hit_moods_all:
        adj -= 8.0
    if author == "艾米莉·勃朗特" and is_modern_era:
        adj -= 8.0

    campus_markers = ("高中", "实验班", "校园", "大学", "班级", "保送", "教室", "学生", "老师", "留守儿童", "学校")
    workplace_family_markers = ("职场", "大厂", "公司", "部门", "裁员", "绩效", "年夜饭", "老宅", "离婚", "抚养权", "三代同堂", "婆媳")
    is_campus = any(m in text for m in campus_markers)
    is_realist_social = is_campus or any(m in text for m in workplace_family_markers)
    has_twist_cue = any(w in text for w in ("反转", "骗局", "竟是", "真相大白"))
    if is_realist_social and not has_twist_cue:
        if role_hint == "bone" and author in ("鲁迅", "简·奥斯汀", "契诃夫", "陀思妥耶夫斯基", "托尔斯泰"):
            adj += 7.0
        if is_campus and author in ("欧·亨利", "王尔德"):
            adj -= 10.0
    return adj


def _pick_role_quote(
    role_hint: Optional[str],
    dim_quotes: Dict[str, str],
    features: Dict[str, List[Dict[str, object]]],
    text: str,
) -> str:
    order_map = {
        "bone": ("structure", "pacing", "genre", "relationship", "mood"),
        "flesh": ("relationship", "genre", "structure", "mood", "pacing"),
        "flavor": ("mood", "pacing", "structure", "genre", "relationship"),
    }
    pref_order = order_map.get(role_hint or "", ("genre", "structure", "mood", "relationship", "pacing"))
    for dk in pref_order:
        if dk in dim_quotes:
            return dim_quotes[dk]
    for dk in pref_order:
        if features.get(dk):
            return str(features[dk][0]["quote"])
    return _extract_clause_quote(text, "")


def _score_author_for_outline(
    author: str,
    features: Dict[str, List[Dict[str, object]]],
    text: str,
    role_hint: Optional[str] = None,
) -> Tuple[float, str, str]:
    """Score one author against 5-dim outline features with role-specific quote & reason grounding."""
    tr = AUTHOR_TRAITS[author]
    score = 0.0
    matched_notes: List[str] = []
    dim_quotes: Dict[str, str] = {}

    modern_era_markers = ("八十年代", "九十年代", "下海", "国营工厂", "上市公司", "改革", "电竞", "急诊科")
    is_modern_era = any(m in text for m in modern_era_markers)
    dim_map = [
        ("genre", "genres", 22.0, "题材"),
        ("structure", "structures", 14.0 if role_hint == "bone" else 12.0, "结构"),
        ("mood", "moods", 14.0 if role_hint == "flavor" else 10.0, "基调"),
        ("relationship", "rels", 12.0 if role_hint == "flesh" else 9.0, "关系"),
        ("pacing", "pacings", 6.0, "节奏"),
    ]
    for dim_key, trait_key, weight, cn_name in dim_map:
        for rank, item in enumerate(features.get(dim_key, [])):
            if dim_key == "genre" and item["label"] == "历史" and is_modern_era and author == "金庸":
                continue
            if item["label"] in tr[trait_key]:
                score += weight * (1.0 if rank == 0 else 0.5)
                dim_quotes.setdefault(dim_key, str(item["quote"]))
                matched_notes.append(f"{cn_name}「{item['label']}」")
                break

    score += _apply_social_and_register_calibration(author, features, text, role_hint, is_modern_era)
    if role_hint == "bone":
        score += _apply_bone_structural_gates(author, tr, features, text)

    best_quote = _pick_role_quote(role_hint, dim_quotes, features, text)
    match_str = "、".join(matched_notes[:3]) if matched_notes else "大纲整体语境"
    reason = f"针对大纲「{best_quote}」体现的{match_str}，用其「{tr['strength']}」精准承接"
    return round(score, 1), best_quote, reason

def render_copyable_prompt(
    combo_name: str,
    roles: Dict[str, Dict[str, str]],
    axes: List[str],
    near_kin_notes: List[str],
    feature_summary: str,
) -> str:
    """Generate a complete, ready-to-paste rewriting instruction for beginners."""
    bone_a, flesh_a, flavor_a = roles["bone"]["author"], roles["flesh"]["author"], roles["flavor"]["author"]
    bans = [
        str(AUTHOR_TRAITS[bone_a]["ban"]),
        str(AUTHOR_TRAITS[flesh_a]["ban"]),
        str(AUTHOR_TRAITS[flavor_a]["ban"]),
        "全局禁用 AI 套话（如「空气仿佛凝固」「不禁陷入沉思」「这一刻他终于明白」）与廉价结尾升华",
    ]
    checks = [
        f"结构自检（{bone_a}）：{AUTHOR_TRAITS[bone_a]['check']}",
        f"细节自检（{flesh_a}）：{AUTHOR_TRAITS[flesh_a]['check']}",
        f"腔调自检（{flavor_a}）：{AUTHOR_TRAITS[flavor_a]['check']}",
    ]
    nk_block = ("\n【近亲防串味分工】\n- " + "\n- ".join(near_kin_notes) + "\n") if near_kin_notes else ""
    return (
        f"请严格按以下「{combo_name}」三元互补文风组合扩写/改写我的小说正文（互补轴：{' / '.join(axes)}；匹配大纲特征：{feature_summary}）：\n\n"
        f"【三位分工】\n"
        f"- 骨（叙事结构）= {bone_a}：{roles['bone']['reason']}。\n"
        f"- 肉（场景细节）= {flesh_a}：{roles['flesh']['reason']}。\n"
        f"- 味（语言腔调）= {flavor_a}：{roles['flavor']['reason']}。\n"
        f"{nk_block}\n"
        f"【反大模型叙事重力三钉（必守）】\n"
        f"- 关系不洗白：看客或对立角色不得在结尾突然变热心好人；主要人物保留至少一处不体面的小算盘、敷衍或回避。\n"
        f"- 伏笔不圆满：至少一处前文铺垫偏轨、落空或被现实打断，拒绝作文式严丝合缝回收。\n"
        f"- 收尾提前一拍：砍掉最后一句带暖意、总结感或文旅空镜式定格，停在具体琐事或未解的尴尬上。\n\n"
        f"【硬性禁用项】\n"
        + "\n".join(f"- {b}" for b in bans)
        + "\n\n【交付前自检（动笔后逐条核对）】\n"
        + "\n".join(f"{i}. {c}" for i, c in enumerate(checks, 1))
        + "\n\n【把你的大纲或待改写正文贴在这里】：\n（粘贴正文后直接发送）"
    )


def _build_combo_payload(
    name: str,
    source: str,
    bone: str,
    flesh: str,
    flavor: str,
    score: float,
    features: Dict[str, List[Dict[str, object]]],
    text: str,
    feature_summary: str,
) -> Dict[str, object]:
    comp = check_complementarity(bone, flesh, flavor)
    nk = detect_near_kin_notes(bone, flesh, flavor)

    role_labels = {"bone": "骨（叙事结构）", "flesh": "肉（场景细节）", "flavor": "味（语言腔调）"}
    roles: Dict[str, Dict[str, str]] = {}
    for rkey, author in (("bone", bone), ("flesh", flesh), ("flavor", flavor)):
        _, quote, base_reason = _score_author_for_outline(author, features, text, role_hint=rkey)
        roles[rkey] = {
            "role_label": role_labels[rkey],
            "author": author,
            "quote": quote,
            "reason": base_reason,
        }

    prompt = render_copyable_prompt(name, roles, comp["axes"], nk, feature_summary)
    return {
        "name": name,
        "source": source,
        "score": round(score, 1),
        "roles": roles,
        "complementarity": comp,
        "near_kin_notes": nk,
        "exemption_notes": get_combo_exemption_notes(bone, flesh, flavor),
        "copyable_prompt": prompt,
    }


def _genre_anchor_adj(
    b: str, fl: str, fv: str, top_genres: set, primary_genre: str, is_modern_era: bool
) -> float:
    if not top_genres:
        return 0.0
    adj = 0.0
    for a in (b, fl, fv):
        a_genres = set(AUTHOR_TRAITS[a]["genres"])
        if is_modern_era and a == "金庸":
            a_genres = a_genres - {"历史"}
        if primary_genre and primary_genre in a_genres:
            adj += 10.0
        elif top_genres & a_genres:
            adj += 5.0
        else:
            adj -= 9.0
    return adj


def _collect_preset_and_dynamic_combos(
    features: Dict[str, List[Dict[str, object]]],
    text: str,
    author_scores: Dict[str, Tuple[float, str, str]],
) -> List[Tuple[float, str, str, str, str, str]]:
    top_genres = {x["label"] for x in features["genre"][:2]}
    primary_genre = features["genre"][0]["label"] if features["genre"] else ""
    modern_era_markers = ("八十年代", "九十年代", "下海", "国营工厂", "上市公司", "改革", "电竞", "急诊科")
    is_modern_era = any(m in text for m in modern_era_markers)

    # Precompute role-specific author scores once (zero drift, ~20x faster than inner-loop recomputation)
    role_scores = {
        role: {a: _score_author_for_outline(a, features, text, role_hint=role)[0] for a in AUTHOR_TRAITS}
        for role in ("bone", "flesh", "flavor")
    }

    candidates: List[Tuple[float, str, str, str, str, str]] = []
    seen_triples = set()

    for p in PRESET_COMBOS:
        b, fl, fv = str(p["bone"]), str(p["flesh"]), str(p["flavor"])
        chk = check_complementarity(b, fl, fv)
        if not chk["valid"]:
            continue
        pscore = (
            role_scores["bone"][b] * 1.45
            + role_scores["flesh"][fl] * 1.0
            + role_scores["flavor"][fv] * 0.90
            + min(len(chk["axes"]), 3) * 1.5
            + _genre_anchor_adj(b, fl, fv, top_genres, primary_genre, is_modern_era)
            + (10.0 if top_genres & set(p["genres"]) else 0.0)
        )
        seen_triples.add((b, fl, fv))
        candidates.append((pscore, str(p["name"]), str(p["source"]), b, fl, fv))

    bone_pool = [a for a, _ in sorted(
        [(a, role_scores["bone"][a]) for a in AUTHOR_TRAITS if "bone" in AUTHOR_TRAITS[a]["roles"]],
        key=lambda x: (-x[1], x[0]),
    )[:8]]
    flesh_pool = [a for a, _ in sorted(
        [(a, author_scores[a][0] + (5.0 if "flesh" in AUTHOR_TRAITS[a]["roles"] else 0.0)) for a in AUTHOR_TRAITS],
        key=lambda x: (-x[1], x[0]),
    )[:8]]
    flavor_pool = [a for a, _ in sorted(
        [(a, author_scores[a][0] + (5.0 if "flavor" in AUTHOR_TRAITS[a]["roles"] else 0.0)) for a in AUTHOR_TRAITS],
        key=lambda x: (-x[1], x[0]),
    )[:8]]

    for b in bone_pool:
        for fl in flesh_pool:
            if fl == b:
                continue
            for fv in flavor_pool:
                triple = (b, fl, fv)
                if fv in (b, fl) or triple in seen_triples:
                    continue
                chk = check_complementarity(b, fl, fv)
                if not chk["valid"]:
                    continue
                dscore = (
                    role_scores["bone"][b] * 1.45
                    + role_scores["flesh"][fl] * 1.0
                    + role_scores["flavor"][fv] * 0.90
                    + min(len(chk["axes"]), 3) * 1.5
                    + _genre_anchor_adj(b, fl, fv, top_genres, primary_genre, is_modern_era)
                    + (3.0 if "bone" in AUTHOR_TRAITS[b]["roles"] else 0.0)
                    + (2.5 if "flesh" in AUTHOR_TRAITS[fl]["roles"] else 0.0)
                    + (2.5 if "flavor" in AUTHOR_TRAITS[fv]["roles"] else 0.0)
                )
                seen_triples.add(triple)
                candidates.append((dscore, f"动态互补（{b}骨 + {fl}肉 + {fv}味）", "动态互补生成", b, fl, fv))

    candidates.sort(key=lambda x: (-x[0], x[1]))
    return candidates


def _select_diverse_combos(
    candidates: List[Tuple[float, str, str, str, str, str]]
) -> List[Tuple[float, str, str, str, str, str]]:
    selected: List[Tuple[float, str, str, str, str, str]] = []
    used_bones = set()
    used_sets = set()
    for item in candidates:
        fset = frozenset((item[3], item[4], item[5]))
        if fset in used_sets or (selected and item[3] in used_bones and len(candidates) > 5):
            continue
        selected.append(item)
        used_sets.add(fset)
        used_bones.add(item[3])
        if len(selected) == 3:
            return selected
    for item in candidates:
        fset = frozenset((item[3], item[4], item[5]))
        if fset not in used_sets:
            selected.append(item)
            used_sets.add(fset)
            if len(selected) == 3:
                break
    return selected


def analyze_outline(text: str) -> Dict[str, object]:
    """Analyze a novel outline across 5 dimensions and recommend 1 primary combo + 2 backup combos + top 3 authors."""
    features = extract_outline_features(text)
    summary_parts = [
        f"{DIM_LABELS_CN[dim]}={'/'.join(str(x['label']) for x in features[dim][:2])}"
        for dim in ("genre", "mood", "structure", "relationship", "pacing")
        if features[dim]
    ]
    feature_summary = "；".join(summary_parts)

    author_scores = {a: _score_author_for_outline(a, features, text) for a in AUTHOR_TRAITS}
    ranked_authors = sorted(author_scores.items(), key=lambda kv: (-kv[1][0], kv[0]))
    top_authors = [{"author": a, "score": sc, "quote": qt, "reason": rs} for a, (sc, qt, rs) in ranked_authors[:3]]

    candidates = _collect_preset_and_dynamic_combos(features, text, author_scores)
    selected = _select_diverse_combos(candidates)
    built = [
        _build_combo_payload(name, src, b, fl, fv, sc, features, text, feature_summary)
        for sc, name, src, b, fl, fv in selected
    ]
    return {
        "version": "5.9.1",
        "feature_summary": feature_summary,
        "feature_hits": features,
        "primary_combo": built[0],
        "backup_combos": built[1:3],
        "top_authors": top_authors,
    }

def format_outline_report(res: Dict[str, object], source_label: str = "<inline>") -> str:
    """Format a human-readable outline recommendation report."""
    lines = [
        f"=== SEPIA LINT // 大纲分析与文风组合推荐 ({source_label}) ===",
        "",
        "【一、五维特征命中表】",
        "| 维度 | 命中标签 | 命中关键词 | 大纲原句片段 |",
        "| :--- | :--- | :--- | :--- |",
    ]
    fh = res["feature_hits"]
    for dim in ("genre", "mood", "structure", "relationship", "pacing"):
        items = fh.get(dim, [])
        if not items:
            lines.append(f"| {DIM_LABELS_CN[dim]} | （未显式命中） | — | — |")
        else:
            lbls = " / ".join(x["label"] for x in items[:3])
            kws = "、".join(items[0]["keywords"][:3])
            qt = items[0]["quote"]
            lines.append(f"| {DIM_LABELS_CN[dim]} | {lbls} | {kws} | 「{qt}」 |")

    pc = res["primary_combo"]
    lines.extend([
        "",
        f"【二、主推组合】{pc['name']}（来源：{pc['source']} | 匹配分 {pc['score']}）",
        f"互补校验：PASS（{' / '.join(pc['complementarity']['axes'])}）",
    ])
    for rk in ("bone", "flesh", "flavor"):
        r = pc["roles"][rk]
        lines.append(f"  - {r['role_label']}：{r['author']} — {r['reason']}")
    if pc["near_kin_notes"]:
        for n in pc["near_kin_notes"]:
            lines.append(f"  * {n}")
    lines.extend([
        "",
        "【风格豁免与底线仲裁（底线优先：套话/主题解释无人豁免）】",
        *[f"  - {en}" for en in pc.get("exemption_notes", [])],
        "",
        "【可直接复制改写指令（主推组合）】",
        "```text",
        pc["copyable_prompt"],
        "```",
        "",
        "【三、备选 2 组合】",
    ])
    for idx, bc in enumerate(res["backup_combos"], 1):
        lines.append(f"{idx}. {bc['name']}（{bc['source']} | 匹配分 {bc['score']} | 互补：{' / '.join(bc['complementarity']['axes'])}）")
        for rk in ("bone", "flesh", "flavor"):
            r = bc["roles"][rk]
            lines.append(f"   - {r['role_label']}：{r['author']} — {r['reason']}")
        if bc["near_kin_notes"]:
            for n in bc["near_kin_notes"]:
                lines.append(f"   * {n}")

    lines.extend(["", "【四、Top 3 单人作家】"])
    for idx, a in enumerate(res["top_authors"], 1):
        lines.append(f"  {idx}. {a['author']}（匹配分 {a['score']}）— {a['reason']}")

    return "\n".join(lines)
