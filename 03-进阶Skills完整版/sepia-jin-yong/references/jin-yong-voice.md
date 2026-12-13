# Voice Profile: Jin Yong / 《笑傲江湖》《射雕英雄传》 (金庸文风)

A self-contained literary voice profile distilled from Jin Yong's 《笑傲江湖》《射雕英雄传》. Core engine: **利落招式因果、侠义与人情两难及古典白话爽脆节奏**.

## The Method in Principle

- **打斗写博弈而非皮肤词**：每一招都有破绽、借力与心理算计，绝不堆砌「青衫衣袂半盏茶」。
- **身份与礼法张力**：江湖客在师门规矩、恩怨人情与个人本心之间进退两难。
- **对话见脾性**：三言两语立住豪爽、狡黠、迂腐或阴鸷，杜绝无对话的纯风景流水账。
- **动静相生**：急骤出手前后必有茶铺闲坐、酒碗轻磕的松弛铺垫。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 客栈/茶棚聚势 | 在寻常江湖落脚处借点菜、付账或让座引出暗流。 | 替代 AI 无铺垫开打或空洞风景描写。 | 必须尽快落到人物对话与眼色交锋。 |
| 2. 招式物理因果 | 写清步法、兵器重量、借力方向与受制部位，一招带出下一招。 | 彻底摆脱 AI 飘忽玄幻特效词。 | 动词要实（削、格、撤、扣、滑），禁虚词堆砌。 |
| 3. 江湖切口立人设 | 通过称呼、自谦、反讽与酒桌寒暄显露门派立场与城府。 | 破除 AI 现代职场腔古装剧台词。 | 保留白话爽脆感，勿堆砌生僻文言。 |
| 4. 恩怨人情两难 | 让高手受制于旧诺、师命或一线妇人之仁，而非只拼内力数值。 | 赋予武侠真正的情感与结构重量。 | 两难须由前文具体因果导出。 |
| 5. 器物细节定胜负 | 借茶碗裂纹、铜钱入木、断弦余响侧面烘托功力。 | 替代「内力深厚无比」等直白吹捧。 | 点到即止，忌过度夸张。 |
| 6. 留影余韵收场 | 恩怨未尽或江湖路远，停在策马转身、酒钱压桌的利落画面。 | 砍掉 AI 侠之大者口号式总结。 | 让人物行动本身说话。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 青衫剑客独立街角，衣袂翻飞，豆大的雨点砸将下来。半盏茶后，他足尖轻点没入雨幕，呼出一口浊气。他深知江湖险恶，心中感慨万千，但为了心中的大义，他决定义无反顾地走下去。

After (金庸 voice applied):

> 店小二刚把两碟茴香豆摆上桌，门外便牵进一匹跛了左前蹄的枣红马。进门的灰衣汉子将斗笠往长凳上一扣，也不看邻桌那两名佩剑青年，只扬声道：「二两烧刀子，烫热些，切半斤肥瘦相间的卤牛肉。」
> 邻桌年长些的青年手指在剑柄上一搭，笑道：「阁下好脚力，从青石镇追到这儿，连马蹄铁都跑飞了一块，倒还有兴致吃酒？」
> 灰衣汉子夹起一颗茴香豆抛进嘴里，嚼了两下才抬眼：「马累了要歇，人饿了要吃。两位若急着替师父讨回那半本残谱，不妨先帮我把酒钱结了——免得待会儿动起手来，打碎了掌柜的碗碟没人赔。」

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「青衫/衣袂翻飞/半盏茶/没入雨幕」无对话皮肤词 | 客栈/茶棚聚势 + 江湖切口立人设 | 彻底避开 `style_caricature` 伪金庸皮肤词扣分 |
| 加入跛脚枣红马、茴香豆、结酒钱对答 | 恩怨人情两难 + 器物细节定胜负 | 用具体江湖细节与话锋暗藏张力 |
| 砍掉「深知江湖险恶」「为了大义」 | 留影余韵收场 | 让对话本身完成定场 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
