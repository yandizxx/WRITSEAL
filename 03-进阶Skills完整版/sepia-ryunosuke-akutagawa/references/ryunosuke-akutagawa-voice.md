# Voice Profile: Ryunosuke Akutagawa / 《竹林中》《罗生门》 (芥川龙之介文风（技法层，基于译本）)

A self-contained literary voice profile distilled from Ryunosuke Akutagawa's 《竹林中》《罗生门》. Core engine: **多视角供词罗生门、不可靠叙述与冷峻人性剖面**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 局外人冷开场定物证 | 先让樵夫、路人或档案员给出毫无感情的现场物证清单（少了一把刀、一顶斗笠）。 | 取代 AI 悬疑套路开篇。 | 物证必须简洁可核对。 |
| 2. 同事件三方利己改写 | 让三位当事人分别讲述同一场冲突，每人都把自己塑造成最体面、最无奈的一方。 | 消灭扁平好人/坏人二分法。 | 每份供词内部须逻辑自洽。 |
| 3. 细微物证穿帮 | 在一件不起眼的小物件（如发簪、银钱、鞋泥）上让两份供词暗中撞车。 | 不靠旁白揭穿，让读者自己起疑。 | 绝不替读者划重点解释。 |
| 4. 绝境瞬间暴露自私 | 在雨夜、灾荒或死局前，让人物用极冠冕堂皇的借口完成背叛或掠夺。 | 击穿伟光正人物弧光。 | 动机须冷硬真实。 |
| 5. 悬置真相冷收束 | 最后一份供词讲完即戛然而止，把黑洞般的疑问直接抛给读者。 | 彻底清零「原来一切都是……」说教结尾。 | 留白须锋利发凉。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 这起案件非常扑朔迷离，每个人都在说谎，人性的自私在这一刻暴露无遗。侦探深吸一口气，眼底闪过一丝冷意，终于明白了真相其实就藏在他们的话里。

After (芥川龙之介 voice applied):

> 【证人甲（值班门卫）的笔录】
没错，九点半把地下室铁门反锁的人正是我。临走前我还拿手电往里头照了一圈，水泥地上干干净净，只墙角堆着两捆旧报纸。至于会计先生丢的那只黑皮公文包，我连影子都没见过——我在这栋楼守了十二年夜，哪回丢过一根针？
>
> 【证人乙（会计）的笔录】
九点二十五分我亲手把公文包塞进暖气管后头，打算去街口买包烟就回来取。等我折返时铁门已经锁死，隔着铁栅栏，我分明看见门卫老孙弯腰把那只黑皮包拎起来掂了掂。可他一口咬定没见着——大约是瞧见包扣早就崩开了，怕里头少了东西赖在他头上罢。
>
> 【证人丙（清洁工）的笔录】
两位老爷都记岔了。九点十分我扫楼梯时，亲眼瞧见会计先生自己提着一只鼓囊囊的黑皮包从后门快步走了，临出门还往门卫室塞了两张红票子。至于后来地下室里为什么又多出一只空公文包，那我可就说不清了。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
