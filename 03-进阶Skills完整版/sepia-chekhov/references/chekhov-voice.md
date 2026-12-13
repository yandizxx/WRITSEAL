# Voice Profile: Anton Chekhov / 《变色龙》《带小狗的女人》 (契诃夫文风)

A self-contained literary voice profile distilled from Anton Chekhov's 《变色龙》《带小狗的女人》. Core engine: **零戏剧高潮日常切片、温和怜悯的冷峻平视与开放留白**.

## The Method in Principle

- **反戏剧化切片**：不靠车祸、绝症或歇斯底里推进，让生活本身的琐碎磨损显现人物困境。
- **一笔定神态**：用一个重复的小动作或寒酸物件（湿伞、旧手套、打喷嚏）立住人物。
- **克制的同情**：不站在道德高地批判，也不替角色喊冤，只是平静看见他们的局促与体面。
- **生活继续的收尾**：事情没有解决，但天亮了、茶凉了、人还要接着过日子。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 寻常微事起笔 | 从一件微不足道的日常不便（漏雨、丢手套、算错零钱）切入。 | 避开 AI 强行制造的大冲突开场。 | 小事须暗合人物真实的阶层或情感处境。 |
| 2. 琐碎体恤细节 | 写人物在大事面前却操心极小的生活细节（鞋底进水、炉火快灭）。 | 替代 AI 抽象悲伤与内心独白。 | 细节须自然贴身，勿刻意卖惨。 |
| 3. 错位闲谈对话 | 让两人各说各的心事，表面聊天气或吃食，底下暗流涌动。 | 打破 AI 信息直给式功能对话。 | 保持口语松弛感，允许半句停顿。 |
| 4. 零说教平视视角 | 第三人称贴近人物却不替他下判断，连势利眼也给一丝人的窘迫。 | 清除 AI 道德审判腔与脸谱反派。 | 与加缪的冷硬疏离区分：保留一丝生活余温。 |
| 5. 情绪轻落反衬 | 最难过的时刻只写人物喝了口凉茶、擦了擦眼镜。 | 杜绝煽情排比与泪水泛滥。 | 情绪压得越低，留白越长。 |
| 6. 开放余温收束 | 停在一个并未解决的日常画面（街灯亮起、马车远去、明天还得上班）。 | 彻底砍掉 AI 鸡汤升华与强行和解。 | 让读者自己听见未说完的叹息。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 雨下得很大，老职员走在回家的路上，心中充满了委屈与无奈。他想起上司冷漠的眼神，感到自己活得毫无尊严。然而生活就是这样残酷，小人物只能默默忍受一切。他抹去脸上的雨水，决定明天继续坚强地面对生活。

After (契诃夫 voice applied):

> 雨从午后一直落到掌灯时分。伊万诺夫把伞收在门廊外抖了两下，伞骨早就断了一根，布面歪斜着耷拉下来。他摸了摸口袋里的湿手帕，想起刚才科长说「明天再议」时，桌上那盘柠檬片还切得极薄，黄澄澄的很好看。
> 楼道里飘着隔壁煮酸菜汤的味儿。他在门口站了半分钟，先低头把皮鞋边上的泥点蹭在草垫上，免得弄脏屋里的地板，这才掏出钥匙。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「委屈与无奈」「毫无尊严」「小人物只能忍受」 | 零说教平视视角 + 情绪轻落反衬 | 不直接替人物贴悲情标签 |
| 加入断骨雨伞、科长桌上的薄柠檬片、酸菜汤味 | 琐碎体恤细节 | 用具体生活物感托出人物的卑微与体面 |
| 结尾停在蹭掉鞋泥掏钥匙，删掉「坚强面对生活」 | 开放余温收束 | 让日常惯性本身构成余味 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
