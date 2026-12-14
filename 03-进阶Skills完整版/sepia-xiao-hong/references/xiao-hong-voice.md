# Voice Profile: Xiao Hong / 《呼兰河传》《生死场》 (萧红文风)

A self-contained literary voice profile distilled from Xiao Hong's 《呼兰河传》《生死场》. Core engine: **质朴童年仰视视角、东北黑土物候白描与散文化悲悯日常**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 严寒与大地起手 | 直接写裂口的冻土、呼白气的马嘴、结冰的水桶，不加一句「冬天真冷啊」。 | 取代 AI 抒情气候描写。 | 落到泥土、声音与皮肤体感。 |
| 2. 童年低机位看世事 | 用孩子够不着柜台、蹲在墙根看蚂蚁与大泥坑的高度去观察大人们的忙乱。 | 打破成人全知视角说教感。 | 严守孩子的认知与表达边界。 |
| 3. 荒诞日常平淡带过 | 把镇上离奇的倒霉事或悲剧用拉家常的平淡口吻讲完，不拔高、不落泪。 | 制造直击人心的反差悲悯。 | 越是不煽情，后劲越足。 |
| 4. 园子与作坊的杂乱生机 | 细写扎彩铺的碎纸秫杆、后园里乱长的倭瓜花与蜻蜓，保留粗糙鲜活的生命力。 | 替代精致盆景式乡土描写。 | 容许琐碎与不整齐。 |
| 5. 四季轮转静收束 | 在冬雪再落、园子荒了或旧人不在的极淡一句话里收尾。 | 清零 AI 致敬故乡式抒情尾句。 | 余味清冷而绵长。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 故乡的冬天非常寒冷，人们的生活充满了苦难和无奈。看着院子里凋零的花草，我心里感到无比悲伤，终于明白童年已经一去不复返了，只剩下无尽的怀念。

After (萧红 voice applied):

> 一进腊月，院子里的井台就冻成了一个光溜溜的大冰坨。挑水的汉子走过去，扁担吱扭吱扭响，脚底下打着滑，半桶水晃出来泼在冰面上，转眼又结成一层新冰，厚得像磨盘。
>
> 东头杂货铺门口挂着一串冻得硬邦邦的红灯笼，风一吹，碰得啪啪直响。我和祖父蹲在门槛里边剥葵花籽，看见拉煤的大车陷在巷口那道冻辙里，车夫挥着鞭子吆喝了半晌，辕马鼻孔里喷出两股白雾，前蹄刨着冻土就是挪不动步。围着看的人拢着手站在墙根晒太阳，谁也没去推一把。等日头偏西，大车不知怎么到底还是拉过去了，只留下一道深沟，明天大概还会陷住下一辆。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
