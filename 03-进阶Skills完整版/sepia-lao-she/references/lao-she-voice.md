# Voice Profile: Lao She / 《骆驼祥子》《茶馆》 (老舍文风)

A self-contained literary voice profile distilled from Lao She's 《骆驼祥子》《茶馆》. Core engine: **京味市井口语、苦中作乐冷幽默与茶馆众生相群戏**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 行当起手定人物 | 三句话内交代人物靠什么手艺吃饭、家伙什儿怎么保养。 | 取代 AI 简历式人设介绍。 | 细节须符合行业真实逻辑。 |
| 2. 茶馆式短促群口 | 三四人同桌各说各的生计，一句话接不上另一句却拼出世道。 | 打破 AI 两人轮流念演讲稿的呆板对话。 | 每人句长控制在 15–30 字内。 |
| 3. 苦中作乐的自嘲 | 在倒霉或吃亏时让人物自己抖一句体面笑话，笑着咽下难处。 | 取代直白哭诉与苦情抒情。 | 笑话越轻巧，底下的心酸越实。 |
| 4. 劳作与暑寒体感 | 用晒裂的柏油路、磨薄的鞋底、一碗凉白开写活生计压力。 | 替代抽象的「生活十分艰辛」。 | 感官落于体力消耗与衣食价钱。 |
| 5. 散场照旧的硬收束 | 一场风波过后，街上照旧吆喝、掌柜照旧拨算盘，不喊口号。 | 清零 AI 励志正能量结尾。 | 保留市井烟火与冷峻余味。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 他在炎热的夏天辛苦工作，汗流浃背，生活非常艰难。老板克扣了他的工资，他心里感到无比愤怒和委屈，但他知道自己没有办法反抗，只能默默忍受命运的不公。

After (老舍 voice applied):

> 三伏天的日头毒得能把柏油路晒出油来。老周蹬着那辆缺了半截挡泥板的三轮车拐进胡同，汗珠子顺着脖子根往下淌，把那件洗得发白的汗衫黏成了第二层皮。
>
> 车刚停稳，货站王胖子就摇着蒲扇踱出来，拿脚尖踢了踢轮胎：「周师傅，这趟算晚了十分钟，按规矩扣二十啊。」老周抹了把脸，咧嘴一乐：「成，王经理，规矩大过天。不过您这表比广播电台快着两刻钟，赶明儿我给您捎块电池换上？」王胖子哼了一声，数出几张皱巴巴的零票拍在车座上。老周把钱揣进贴身兜里，拍拍干瘪的车胎，顺手在胡同口买了个五毛钱的烤白薯，边吹气边往回蹬。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
