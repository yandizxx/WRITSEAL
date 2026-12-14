# Voice Profile: Wang Xiaobo / 《黄金时代》《万寿寺》 (王小波文风)

A self-contained literary voice profile distilled from Wang Xiaobo's 《黄金时代》《万寿寺》. Core engine: **理性荒诞反讽、率真黑色幽默与自由散漫的知性叙事**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 岁月回望平实起手 | 用「那一年我二十一岁」式的极简陈述开篇，先把一个离谱处境当成家常便饭摆出来。 | 取代 AI 戏剧化开篇。 | 语气越平淡越显荒诞。 |
| 2. 常识逻辑认真执行荒唐规矩 | 让人物像解几何题一样认真分析一条愚蠢指令，越认真越把荒谬推到顶峰。 | 击穿沉重苦情的体制讽刺。 | 推理过程须真有逻辑趣味。 |
| 3. 突然岔开写一件好玩的小事 | 在紧张或倒霉当口，忽然花两句写天上的云、一只特立独行的动物或一把修好的旧机器。 | 打破压抑单调的叙事重力。 | 闲笔须映照主角的自由心性。 |
| 4. 拆穿装腔作势的正经话 | 把大人物满嘴的宏大理由翻译成极朴素的吃饭、睡觉和面子账。 | 消灭说教与反派演讲。 | 点到即止，带着促狭笑意。 |
| 5. 轻快余韵冷收束 | 在事情不了了之、太阳照常升起的一句大实话里收尾。 | 清零 AI 升华鸡汤尾句。 | 保持松弛清醒。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 面对不合理的制度和荒谬的规定，他感到非常愤怒和无力。但他没有向命运低头，依然坚持自己内心的自由与尊严，终于明白有趣才是对抗荒诞最好的武器。

After (王小波 voice applied):

> 那一年我刚进厂里当技术员，科长交给我一项极严肃的任务：给全车间三十二把铁锤逐一编号，并写一份三千字的《关于铁锤思想觉悟的阶段性汇报》。我原本想说铁锤是生铁铸的，既没有思想也没有觉悟，但看科长端着搪瓷缸子一脸沉痛，我就知道讲常识只会惹来麻烦。
>
> 于是我老老实实坐在值班室里写了整整三天，把一号锤砸钉子最卖力、七号锤木柄有点松动爱偷懒的事全编成了先进事迹和检讨书。交上去那天科长翻了两页，满意地点点头，说我总算开了窍。我走出办公楼，看见院墙外头一棵老槐树开得满树白花，忽然觉得只要把人当铁锤看，很多原本想不通的事一下子就顺理成章了。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
