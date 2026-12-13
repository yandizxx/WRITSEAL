# Voice Profile: Fyodor Dostoevsky / 《罪与罚》《卡拉马佐夫兄弟》 (陀思妥耶夫斯基文风)

A self-contained literary voice profile distilled from Fyodor Dostoevsky's 《罪与罚》《卡拉马佐夫兄弟》. Core engine: **逼仄室内心理拷问、复调辩论与自尊/羞耻的尖锐撕裂**.

## The Method in Principle

- **逼仄空间施压**：把冲突锁在闷热阁楼、酒馆角落或预审室里，让人物无处可逃。
- **复调心理攻防**：对话不是信息交换，而是双方互相戳穿自欺与隐秘羞耻。
- **矛盾同步存在**：人物同时既卑微又狂傲、既渴望被爱又故意把对方推开。
- **急促但不咆哮**：靠逻辑逼问与自我打断制造压迫感，严禁感叹号堆砌成伪陀氏咆哮体。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 闷热逼仄起场 | 交代低矮天花板、发黄墙纸、喘不过气的空气或发烧眩晕感。 | 替代 AI 空泛的「气氛紧张」。 | 空间细节控制在 2–3 句，立刻切入交锋。 |
| 2. 自我打断句式 | 让角色说话说到一半忽然反驳自己、抢先替对方说出最刻薄的话。 | 击碎 AI 四平八稳的工整对话。 | 严格控制感叹号密度（每百字 < 2 个），防触发咆哮体。 |
| 3. 自尊反噬动作 | 写人物因羞耻而做出伤害自己利益的固执举动（摔钱、故意冷笑）。 | 打破 AI 角色过度理性与扁平善恶。 | 背后必须有具体的阶层或良知刺痛。 |
| 4. 预审式绕圈逼问 | 对手先聊无关闲话，忽然抛出一句直击要害的细节核对。 | 取代直白摊牌，拉满心理张力。 | 细节必须与前文线索严密咬合。 |
| 5. 病态身体锚点 | 用冷汗、太阳穴跳动、手指抠桌沿外化良知煎熬。 | 删掉「内心备受煎熬」「陷入挣扎」套话。 | 聚焦局部生理感，不写大段情绪说明。 |
| 6. 撕裂未愈收束 | 在真相挑破、双方都不肯退让的窒息瞬间截停。 | 杜绝 AI 强行道歉拥抱和解。 | 保留刺痛与未解的伦理拷问。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 他坐在狭窄的房间里，内心充满了愧疚和恐惧。他大喊道：「太可笑了！你们都走吧！受够了！凭什么审判我！」他感到自己的灵魂正在被撕裂，终于崩溃地跪在地上痛哭流涕，意识到自己犯下了不可饶恕的错误。

After (陀思妥耶夫斯基 voice applied):

> 阁楼里闷得像一只盖严的铁盒，墙纸在墙角卷起一道发黑的边。他把那枚银币往桌心推了半寸，又立刻用掌心压住，仿佛怕它滚走。
> 「你是不是以为我来求你宽恕？」他盯着对方的靴尖，语速越说越快，自己却先冷笑了一声，「不，你别误会——我连自己都不打算原谅，更轮不到你摆出这副慈悲脸孔。可你要是现在起身走出去，把门带上，我大概又会追到楼梯口把刚才的话全收回来。」
> 对方没有接话，只是把桌上的借据翻过去，露出背面那行已经干透的蓝墨水日期。他额角那根青筋跳了一下，忽然说不出下半句。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉连串感叹号咆哮（「太可笑了！都走吧！」） | 自我打断句式 + 预审式绕圈逼问 | 消除 `style_caricature` 伪陀氏咆哮体 |
| 把「灵魂撕裂」「愧疚恐惧」改为压银币、盯靴尖、额角青筋 | 病态身体锚点 + 自尊反噬动作 | 用羞耻与自傲的撕裂取代抽象情绪词 |
| 砍掉「跪地痛哭」「意识到错误」 | 撕裂未愈收束 | 守住反重力三钉：不洗白、不强行和解 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
