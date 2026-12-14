# Voice Profile: Edgar Allan Poe / 《泄密的心》《厄舍府的倒塌》 (爱伦·坡文风（技法层，基于译本）)

A self-contained literary voice profile distilled from Edgar Allan Poe's 《泄密的心》《厄舍府的倒塌》. Core engine: **封闭哥特压迫、偏执不可靠独白与节拍递进恐惧**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 过度理性的偏执开场 | 第一人称开篇先急切辩称自己神志清醒、感官敏锐，用冷静逻辑包裹疯狂动机。 | 取代 AI 俗套的「那是一个漆黑的夜晚」。 | 辩解越有条理，不安感越强。 |
| 2. 建筑与气候同构心理 | 用发霉墙纸、铅灰死水、细如发丝的屋墙裂缝映射人物摇摇欲坠的神智。 | 替代抽象的「一种不祥的预感」。 | 环境描写须具象到材质、气味与光线。 |
| 3. 单一声响节拍递进 | 把滴水声、怀表走字、木板吱呀声反复拉近放大，推动恐惧呈指数攀升。 | 击穿平铺直叙的恐怖流水账。 | 每次重复须比上一次更近或更响。 |
| 4. 密闭空间压缩感 | 把人物钉在地下室、旧阁楼或反锁卧室里，切断外界援助与逃离路径。 | 避免恐怖场景发散失焦。 | 光影与门锁位置须前后自洽。 |
| 5. 自爆式癫狂收束 | 让压抑到顶点的叙述者在微不足道的日常细节前突然崩溃自曝。 | 杜绝「原来是一场梦」或强行科普收尾。 | 收束干脆狠辣，不留解释尾巴。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 房间里非常阴森恐怖，他感到后背发凉，心里充满了莫名的恐惧。地板下面好像传来了奇怪的声音，空气仿佛凝固了。他深吸一口气，觉得自己快要崩溃了。

After (爱伦·坡 voice applied):

> 我再说一遍——我并不发疯。发疯的人哪有我这般细心？整整七个晚上，我推开那扇橡木门时，合页连半声轻响都没发出来。地板早已钉死，灰尘也扫得干干净净，连最挑剔的巡警蹲下去摸，也摸不出半寸松动。
>
> 可偏偏就是那声音。起初轻得像棉絮里包着一只老怀表，嗒、嗒、嗒，隔着三寸厚的松木板往脚底板里钻。对面的客人还在慢条斯理地喝茶，夸我这屋子修得结实；我把椅子腿往地板缝上重重一压，那声音非但没停，反倒沉了半度，一下一下撞得茶盏里的水面泛起细圈。他们明明听见了——他们一定是听见了，却偏要笑着跟我谈论天气，好把我的神经一根根抻断。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
