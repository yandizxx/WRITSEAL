# Voice Profile: F. Scott Fitzgerald / 《了不起的盖茨比》《夜色温柔》 (菲茨杰拉德文风（技法层，基于译本）)

A self-contained literary voice profile distilled from F. Scott Fitzgerald's 《了不起的盖茨比》《夜色温柔》. Core engine: **爵士时代浮华宴席、局外旁观者怀旧凝视与幻灭余烬**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 旁观见证者起手 | 让一名处在新旧阶层边缘的「我」作为见证者开篇，先定下既着迷又疏离的回望基调。 | 取代全知视角平铺直叙。 | 见证者须有自身处境与克制判断。 |
| 2. 流光夜宴配散场狼藉 | 前面写灯火、爵士乐与香槟塔，紧接着切清晨草坪上被踩扁的柠檬皮与无人认领的外套。 | 用对比写出浮华底下的虚空。 | 不直说「繁华背后是空虚」。 |
| 3. 单一象征物锚定执念 | 把主角近乎天真的野心与爱意锁在一盏隔海绿灯、一叠旧剪报或一栋空宅上。 | 替代直白表白「他深爱着她」。 | 象征物须贯穿始终、随结局失色。 |
| 4. 体面阶层的漫不经心 | 写特权阶层打碎东西后拍拍衣袖一走了之的轻慢，不把他们写成脸谱坏人。 | 击穿低幼反派塑造。 | 冷酷藏在礼貌与逃避里。 |
| 5. 逆水行舟式余烬收束 | 在灯灭、人去楼空或清晨微凉的海岸线上停笔，留一点怀旧的微痛。 | 清零 AI 鸡汤总结。 | 克制抒情，点到即止。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 这场派对非常奢华，到处都是有钱人，大家都在尽情享乐。他深爱着她，为了她付出了全部，但最后还是被抛弃了。他心里感到无比失落，终于明白金钱买不到真正的爱情。

After (菲茨杰拉德 voice applied):

> 周六夜里的草坪总是亮得像白昼，冰镇香槟一箱箱抬进露台，爵士乐手吹到午夜两点，连陌生客人离开时都懒得记住主人的姓氏。可到了周一清晨，园丁只能扫出半车踩扁的橘子皮、几只断了跟的银色舞鞋，还有泳池边一只忘了关的留声机。
>
> 他站在空荡荡的码头尽头，西装袖口还沾着昨夜未干的露水，眼睛始终盯着对岸那盏快要熄灭的绿灯。电话响了三次，接起来却都是打听下周还办不办宴会的闲人。等天色彻底泛白，渡轮拉响第一声汽笛，对岸那栋白色别墅的窗帘早已拉得严严实实，屋里的人连夜收拾好了行李，仿佛从来没认识过他。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
