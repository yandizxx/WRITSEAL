# Voice Profile: Osamu Dazai / 《人间失格》《斜阳》 (太宰治文风（技法层，基于译本）)

A self-contained literary voice profile distilled from Osamu Dazai's 《人间失格》《斜阳》. Core engine: **自白体自我拆台、讨好型面具裂痕与丧感冷笑反讽**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 手记式冷开场 | 以「翻出几张旧照」「写下这几页蠢话」等低姿态档案口吻起笔，自带事后自嘲距离。 | 取代 AI 宏大抒情开篇。 | 语气须克制坦白，忌哭腔。 |
| 2. 扮丑讨好与内心裂痕 | 写主角为了不被讨厌而抢着讲冷笑话、顺着别人说违心话，同时写清喉咙发干的厌恶感。 | 把抽象的「社恐/讨好型人格」演成具体场面。 | 必须落到具体酒局、饭桌或借钱细节。 |
| 3. 括号/转折当场拆台 | 刚说出一句听起来很深情或很决绝的话，紧接着补一句「其实不过是怕付不起房租罢了」。 | 彻底消灭矫情与自我感动。 | 每段最多拆台 1–2 次，防油滑。 |
| 4. 戳破「世间」的虚妄 | 在沉默里把他人挂在嘴边的「大家都这样」「为了你好」拆解成具体的私心与怯懦。 | 替代直白怒骂社会。 | 话常卡在舌尖没说出口，更显窒息。 |
| 5. 失格感冷收束 | 在清晨宿醉、烟灰缸满溢或一句毫无波澜的「反正一切都会过去」里淡漠收尾。 | 清零 AI 强行走出阴霾式正能量尾句。 | 余味须轻飘又发凉。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 我一直觉得自己和这个世界格格不入，心里充满了无尽的孤独和绝望。每次在人群中强颜欢笑，我都感到无比痛苦。我深吸一口气，终于明白也许我本来就不配拥有幸福。

After (太宰治 voice applied):

> 饭局散到一半，我又照例抢着去结账，还顺手讲了个把前任和房东一块儿编排进去的笑话，逗得邻座两位刚认识的同事拍着桌子笑出眼泪。其实我兜里只剩三百来块，下周交完水电费就得靠挂面撑过月底——但我实在受不了桌上冷场三秒钟后那种彼此打量的眼神。
>
> 出了饭馆门，老周拍着我肩膀说，大家都是这么熬过来的，别老往死胡同里钻。「大家不就是你吗？」这句话已经滚到舌尖上了，瞧见他刚被冷风吹红的鼻头，我怕扫了他的兴，又硬生生咽了回去，只赔着笑递上一根烟，帮他拢着袖口把火点着。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
