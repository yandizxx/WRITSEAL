# Voice Profile: Virginia Woolf / 《达洛维夫人》《到灯塔去》 (弗吉尼亚·伍尔夫文风（技法层，基于译本）)

A self-contained literary voice profile distilled from Virginia Woolf's 《达洛维夫人》《到灯塔去》. Core engine: **意识流动长句、感官触发记忆闪回与钟声切分的多人主观时间**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 微小日常决定起手 | 从一件极轻的家常小事起笔（「她说花由她自己去买」），瞬间推开一整个上午的感官世界。 | 取代 AI 沉重背景交代。 | 动作须具体轻盈。 |
| 2. 感官扳机触发无痕闪回 | 用门轴微吱、冷空气拂面或一阵花香直接切入二十年前的夏天，不用「她突然想起」。 | 彻底消灭生硬回忆转场词。 | 闪回结束须自然接回当下动作。 |
| 3. 公共声响串联多人意识 | 借一声正午钟响或一辆驶过的黑车，把镜头从主角心头无缝滑到街对面陌生人的念头里。 | 制造电影般的多声部主观时间。 | 每次滑移须有共享物理锚点。 |
| 4. 流动长句配极短截停 | 用一气呵成的长复句铺展思绪起伏，紧接着用五六字短句拉回清冷现实。 | 复刻高方差意识流韵律。 | 长句内部保持清晰意象链。 |
| 5. 光影消散式静收束 | 在钟声余波散入空气、客人们步入灯光或一句轻淡的「她就在那里」中收尾。 | 清零 AI 抒情哲理尾句。 | 余味透明而绵长。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 走在清晨的街道上，她突然想起了二十年前的初恋，心里感到既温暖又惆怅。时间过得真快，空气仿佛凝固了。她深吸一口气，终于明白过去的岁月永远留在回忆里了。

After (弗吉尼亚·伍尔夫 voice applied):

> 清晨的玻璃门一推开，合页发出一声极轻的吱呀，潮润的凉气立刻扑上她的手腕——多么清冽，简直像十八岁那年夏天在海边老宅推开百叶窗的早晨，那时候松针落满露台，他正站在碎石路尽头晃着那把生锈的折扇，眉梢还带着一点年轻人特有的不耐烦——可街角报时钟忽然沉沉敲响了十点，铅灰色的余波一圈圈散进湿漉漉的梧桐叶里。花店老板娘已经把那束沾着水珠的白鸢尾包进了牛皮纸，递到她手里。她接过花束，指尖触到微凉的草茎，沿着刚刚洒过水的石砖路继续往前走。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
