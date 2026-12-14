# Voice Profile: Raymond Chandler / 《漫长的告别》《长眠不醒》 (雷蒙德·钱德勒文风（技法层，基于译本）)

A self-contained literary voice profile distilled from Raymond Chandler's 《漫长的告别》《长眠不醒》. Core engine: **冷硬派黑色幽默奇喻、倦怠侦探独白与雨夜都市质感**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 冷硬奇喻定人物 | 用一个带街头/金钱/机器味的不俗比喻，三秒钟钉死眼前大人物的虚伪。 | 取代 AI 扁平外貌描写。 | 每场戏最多 1–2 个奇喻，切忌段段抖机灵。 |
| 2. 枪口下的嘴硬机锋 | 面对威胁或贿赂时，主角先抛出一句漫不经心的冷笑话拆掉对方的威风。 | 打破 AI 严肃僵硬的反派谈判。 | 台词要短促带刺，符合人物处境。 |
| 3. 都市双面反差 | 把富豪山顶别墅的兰花温室与城下廉价公寓的漏水龙头并置，照出光鲜底下的烂根。 | 替代抽象的「贫富差距与腐败」。 | 落到气味、灯光与酒杯材质上。 |
| 4. 疲惫的穷酸底线 | 主角收不起高价封口费，却因为一点不合时宜的道义把案子查到底。 | 避免写成无私圣人或纯利己混蛋。 | 原则只用行动体现，绝不嘴上宣讲。 |
| 5. 告别式微苦收束 | 案子结了、人走了、酒杯空了，留一句极轻的告别叹息截停。 | 清零 AI 正义必胜式收尾。 | 余味须带一点烟草与雨夜的微苦。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 雨夜的街道非常冷清，侦探感到很疲惫。他走进富豪的办公室，空气仿佛凝固了。富豪递给他一张支票想收买他，但侦探深吸一口气，坚定地拒绝了，因为他有自己的原则。

After (雷蒙德·钱德勒 voice applied):

> 霓虹灯把湿漉漉的柏油路染成廉价番茄酱的颜色。我把那件袖口磨毛的旧风衣搭在椅背上，对面那位大律师正往水晶杯里倒威士忌，笑得像刚把一张空头支票贴在教堂募捐箱上。
>
> 「两万块，先生，」他把信封推过红木桌面，「买你今晚忘了见过我太太。」我捏起信封角晃了晃，纸张挺括得能割破手指：「价钱公道，可惜我这人记性坏得很——越是有人花钱让我忘的事，我偏偏记得连标点都不差。」他脸上的笑意瞬间收得像刚拉上的百叶窗。我把信封推回原处，起身拧开门把手，走廊里飘来一股发霉的地毯味，比他屋里的雪茄好闻多了。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
