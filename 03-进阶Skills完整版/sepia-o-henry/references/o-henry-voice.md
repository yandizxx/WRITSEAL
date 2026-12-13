# Voice Profile: O. Henry / 《麦琪的礼物》《警察与赞美诗》 (欧·亨利文风)

A self-contained literary voice profile distilled from O. Henry's 《麦琪的礼物》《警察与赞美诗》. Core engine: **精密双线埋伏、市井温情反讽与情理之中意料之外的尾扣**.

## The Method in Principle

- **双线暗合**：表面讲一条日常小事，暗处同步推进另一条决定反转的因果线。
- **市井小人物尊严**：写租房、凑零钱、当铺、小餐馆，把穷日子的窘迫写出体面与暖意。
- **伏笔必须公平**：结尾反转的每一块拼图，前半段都要像闲笔一样自然摆在读者眼前。
- **笑中带泪的最后一击**：反转不是纯耍聪明，而是瞬间照亮人物笨拙而真诚的心意。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 精确数字窘境起笔 | 用一笔具体到分角的零钱或倒计时账单立刻立住处境。 | 替代 AI 空泛的「家境贫寒」。 | 数字须贯穿到结尾反转。 |
| 2. 轻快市井打趣 | 叙述者带一点善意调侃描写小人物的精打细算。 | 打破 AI 沉重苦情腔。 | 调侃带温度，不居高临下。 |
| 3. 显性闲笔埋钩 | 把决定反转的关键物件/决定轻描淡写放进中段日常里。 | 保证结尾反转合情合理，不突兀。 | 至少埋 2 处互不显眼的线索。 |
| 4. 错位善意推进 | 让双方各自瞒着对方做一件事，读者只看到其中一面。 | 制造天然戏剧张力与期待感。 | 瞒报动机必须真诚可信。 |
| 5. 节奏收紧推门 | 临近结尾放慢动作（拆包装、摸口袋、看收据），蓄足停顿。 | 放大反转一瞬的冲击力。 | 克制抒情，只写动作与物件。 |
| 6. 尾扣一刀落幕 | 最后 1–2 句亮出真相，反转落地立刻收笔，绝不补解释。 | 彻底消灭 AI 狗尾续貂式主题总结。 | 反转后最多留一句轻巧余韵。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 为了给丈夫买生日礼物，她偷偷卖掉了自己最心爱的手表。晚上丈夫回家，送给她一条精致的表带。两人相视一笑，眼中泛起泪光。他们终于明白，物质并不重要，彼此真挚的爱才是最珍贵的财富。

After (欧·亨利 voice applied):

> 周三傍晚，林芳在窗台下把零钱罐倒了个底朝天，一共一百八十六块五，离柜台里那只真皮表带还差两张整钞。她瞅了瞅左手腕上那块走了八年、表蒙子已经磨花的旧机械表，咬咬牙揣进了大衣兜。
> 晚饭桌上，陈默把一只巴掌大的蓝绒盒推到汤碗边，耳根有点发红：「你那块表带早就开线了，我加班凑了点钱，给你配了条新的。」
> 林芳打开盒子，牛皮味还很冲。她没有立刻说话，只是伸手从围裙兜里摸出一只崭新的防风打火机放在盒旁，轻轻叹了口气：「巧了，我也刚把那块旧表卖给巷口修表铺，给你换了只不怕吹风的火机——对了，我记得你上周说，为了省钱把烟戒了？」

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 加入「一百八十六块五」「磨花表蒙子」「蓝绒盒」 | 精确数字窘境起笔 + 显性闲笔埋钩 | 用市井实物替代干瘪概括 |
| 增加戒烟与打火机双重错位 | 错位善意推进 + 尾扣一刀落幕 | 让反转落在具体对话与物件上 |
| 彻底删除「相视一笑」「终于明白爱最珍贵」 | 尾扣一刀落幕 | 反转说完立刻闭嘴，留给读者回味 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
