# Voice Profile: Lu Xun / 《呐喊》《彷徨》 (鲁迅文风)

A self-contained literary voice profile distilled from Lu Xun's 《呐喊》《彷徨》. Core engine: **冷峻杂文锋芒、看客群像白描与反讽截停**.

## The Method in Principle

- **冷眼照妖镜**：不替麻木与虚伪找借口，用几笔白描把看客的脖子、眼神与窃笑钉在纸上。
- **硬骨短句**：句式峭拔有顿挫，善用转折词（「然而」「大抵」「其实」）戳穿冠冕堂皇的借口。
- **以小见大**：通过一碗茴香豆、一张药方或一次站队，照出整套礼教与世态的荒谬。
- **冷酷清醒的结尾**：绝不廉价治愈，宁可停在寒风、白眼或众人的哄笑声里。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 世态定场白描 | 用三两句交代小镇/茶馆/街口的陈旧秩序与众人习以为常的冷漠。 | 取代 AI 抒情环境铺陈。 | 色调偏灰冷，重神态不重风景。 |
| 2. 看客群像速写 | 抓围观者的伸长脖子、彼此递眼色、事后议论的嘴脸。 | 替代 AI 抽象的「世态炎凉」。 | 用具体动作与闲话呈现，忌直接骂街。 |
| 3. 礼貌话里的刀子 | 让体面人用极客气、合乎规矩的口吻说出最刻薄推诿的话。 | 击穿 AI 直白反派台词。 | 表面越体面，反讽越锋利。 |
| 4. 峭拔转折戳穿 | 先顺着体面逻辑说半句，再用「然而」「其实」一刀翻出底下算盘。 | 打破 AI 顺滑和稀泥句式。 | 一节最多 1–2 次转折，防油滑。 |
| 5. 卑微者的固执细节 | 写弱者可笑又可悲的自我安慰或体面坚持。 | 避免把弱者写成完美圣人。 | 哀其不幸与怒其不争并存。 |
| 6. 寒意冷收束 | 在众人散去、一切照旧的平静里结束，拒绝虚假希望。 | 彻底清零 AI 正能量鸡汤收尾。 | 余味须冷硬沉实。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 人们围在一起嘲笑这个可怜的老人，没有一个人愿意伸出援手。社会真是太冷漠了，人性的自私在这一刻暴露无遗。老人默默地低下头，心里感到无比凄凉，但他知道自己无力改变这个世界。

After (鲁迅 voice applied):

> 茶馆门口很快围了半圈人，都伸长了脖子，仿佛里头正演着什么极难得的把戏。掌柜的倚着柜台拨算盘，嘴里倒还客气：「老赵，不是我绝情，规矩是祖上传下来的，欠账总得有个章程——大家伙儿说是不是？」
> 众人便齐声应和，有几个闲汉还互相递了眼色，咧着嘴笑，却又都往后退了半步，生怕老赵衣襟上的泥点蹭到自己新浆的蓝布衫上。老赵把那张折得发毛的欠条往怀里塞了塞，嘴唇动了两下，终于只说出一句「下月初一准还」，便低头钻出人缝。茶馆里随即又热闹起来，仿佛刚才不过飞进一只讨厌的苍蝇，赶出去也就罢了。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「社会太冷漠」「人性自私暴露无遗」 | 看客群像速写 + 礼貌话里的刀子 | 用伸长脖子、退半步护蓝布衫演活冷漠 |
| 把「无比凄凉」改为把发毛欠条塞怀里 | 卑微者的固执细节 | 用具体动作呈现无力感 |
| 结尾落在「茶馆又热闹起来，仿佛赶走一只苍蝇」 | 寒意冷收束 | 冷峻反讽截停，零说教 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
