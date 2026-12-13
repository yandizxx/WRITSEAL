# Voice Profile: Charles Dickens / 《远大前程》《双城记》 (狄更斯文风)

A self-contained literary voice profile distilled from Charles Dickens's 《远大前程》《双城记》. Core engine: **漫画像人物定格、城市雾气质感与带幽默温度的社会全景**.

## The Method in Principle

- **一出场即定漫画剪影**：用极具辨识度的外形、口头禅与职业怪癖让配角过目不忘。
- **环境拟人化**：把雾、煤炭、油灯、法院木桌写出脾气与生命力，而非干瘪背景板。
- **幽默与心酸并存**：讽刺虚伪制度时带机智夸张，写底层小人物时带暖意。
- **多线伏笔收束**：看似闲笔的怪人或旧物件，在后半程与主角命运发生硬咬合。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 城市感官全景起笔 | 用煤烟、雾气、泥泞石板与街市声浪铺开时代质感。 | 替代 AI 干瘪的「繁华都市」概括。 | 控制在 1 段内，迅速切入具体人物。 |
| 2. 标志性怪癖标签 | 给配角一个反复出现的肢体习惯或口头禅（总捻纽扣、说话先清嗓）。 | 解决 AI 配角千人一面问题。 | 每场出现 1–2 次即可，防过度滑稽。 |
| 3. 器物拟人讽刺 | 让账本、铁栅栏、破招牌替主人暴露吝啬或虚荣。 | 替代 AI 模板比喻与直白人物评价。 | 比喻须根植具体行业物感。 |
| 4. 轻快反讽旁白 | 叙述者偶尔以温和机智的语调点破体面人的小算盘。 | 打破 AI 严肃板正的公文腔。 | 讽刺点到即止，不写成现代段子手。 |
| 5. 暖冷对比场景 | 用冷湿街头反衬屋里炭火与烤栗子，强化人情温度。 | 替代抽象的「温暖/冰冷」情绪词。 | 落到具体食物、布料与光影。 |
| 6. 伏笔悬钩收尾 | 让不起眼的信件、旧鞋或门外脚步在段尾埋下命运回响。 | 砍掉 AI 鸡汤总结，增强长篇追读力。 | 伏笔须在后续章节兑现。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 伦敦的冬天非常寒冷，街道上弥漫着浓雾。账房先生是一个极其吝啬冷酷的人，他只关心金钱，对穷人毫无同情心。小伙计在角落里瑟瑟发抖，心中充满了恐惧和绝望，不知道未来的路在何方。

After (狄更斯 voice applied):

> 十一月的煤雾顺着泰晤士河爬上窗台，把事务所的玻璃糊成一块发黄的毛玻璃。老斯克罗格坐在高脚凳上，连他那支鹅毛笔都仿佛怕费墨水，每蘸一次只在墨水瓶沿轻轻点半下。他的算盘珠子拨得又快又脆，活像在数谁欠了他半个便士的命。
> 墙角火炉里只埋着两块核桃大的碎煤，连火星都懒得往上蹿。小伙计把冻得发紫的手指缩进袖口里哈了口气，赶紧又抄起羽毛笔，因为老东家的绿眼罩正隔着账簿缝朝这边偏过来半寸。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「非常寒冷」「极其吝啬冷酷」「毫无同情心」 | 城市感官全景 + 器物拟人讽刺 | 用蘸半下墨水的鹅毛笔与两块碎煤演活吝啬 |
| 把「瑟瑟发抖」「充满恐惧」改为缩袖哈气与眼罩偏半寸 | 暖冷对比场景 + 标志性怪癖标签 | 用具体动作替代抽象情绪词 |
| 砍掉「不知道未来的路在何方」 | 伏笔悬钩收尾 | 停在紧张的当下瞬间 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
