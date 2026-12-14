# Voice Profile: Gu Long / 《多情剑客无情剑》《陆小凤传奇》 (古龙文风)

A self-contained literary voice profile distilled from Gu Long's 《多情剑客无情剑》《陆小凤传奇》. Core engine: **极短句换行诗化武侠、一招定生死留白与浪子孤寂感**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 气候与孤客定场 | 用风、雪、残灯、一壶劣酒三笔立住客栈肃杀气场。 | 取代 AI 冗长场景铺垫。 | 物象精炼至 2–3 个。 |
| 2. 酒桌试探藏杀机 | 两个高手面对面喝酒闲聊，话里句句试探破绽，手却始终离刀柄三寸。 | 打破见面就互报门派开打的俗套。 | 对话简短有锋芒。 |
| 3. 省略过程直落结果 | 跳过三十回合招式拆解，只写一声风响、一滴酒落、刀已回鞘。 | 彻底消灭武侠打斗流水账。 | 留白处须有精确的感官锚点。 |
| 4. 极短句鼓点屏息 | 在决胜或反转瞬间连用 3–4 句十余字短句压缩呼吸。 | 制造高辨识度诗化张力。 | 一章最多用 1–2 次，防油滑。 |
| 5. 浪子独行冷收束 | 赢了也未必欢喜，结账推门走入夜风，不留胜者宣言。 | 清零 AI 热血装逼结尾。 | 余味须苍凉洒脱。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 两位绝世高手在客栈里展开了激烈的交锋，剑气纵横，打得难解难分。空气仿佛凝固了，旁观者都惊呆了。最终主角内力爆发，一剑击败了对手，终于明白江湖的残酷。

After (古龙 voice applied):

> 风很冷，酒很劣，客栈里的油灯只剩半寸灯芯。
>
> 黑衣人把那柄缺了角的铁剑横在桌上，盯着对面的青衫客看了很久：「你从洛阳跟到这里，只为了喝我这壶烧刀子？」青衫客笑了笑，端起粗瓷碗抿了一口：「酒太烈，我怕你一个人喝不完。」
>
> 窗外忽然刮过一阵枯叶。灯花爆了一下。
>
> 没有人看清他是怎么出手的。只听见「叮」的一声轻响，黑衣人桌上的铁剑断成两截，半截剑尖钉进了门框里，还在微微发颤。青衫客已经站起身，在桌上放下一块碎银，推门走进了风雪里。桌上的那碗酒，连一滴都没有洒出来。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
