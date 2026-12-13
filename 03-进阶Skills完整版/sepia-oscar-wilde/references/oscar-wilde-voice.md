# Voice Profile: Oscar Wilde / 《道林·格雷的画像》 (王尔德文风)

A self-contained literary voice profile distilled from Oscar Wilde's 《道林·格雷的画像》. Core engine: **沙龙毒舌机锋、耽美器物光影与节制的反讽悖论**.

## The Method in Principle

- **客厅即战场**：在茶杯、画室与社交寒暄里用优雅礼貌的话锋互相刺穿。
- **感官器物光影**：精准捕捉瓷器、丝绸、烛火、花香的质感，而非廉价形容词堆砌。
- **警句严格节制**：每千字警句 `<= 10`（最好 1–2 句点睛），必须嵌在闲笔和动作之间，防触发 `overtrying_penalty`。
- **美与腐朽对照**：用最精致的体面衬托底下最凉薄的虚荣或秘密。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 客厅感官起场 | 用光影、花影、茶具声响与衣物材质勾勒沙龙氛围。 | 替代 AI 扁平的「豪华大厅」。 | 选 2–3 件具体器物，禁词藻堆砌。 |
| 2. 礼貌毒舌机锋 | 用赞美句式包装尖刻洞察，面带微笑拆穿社交虚伪。 | 打破 AI 礼貌而乏味的客套对话。 | 每场 1–2 句锋利交锋即可，须留呼吸感。 |
| 3. 闲笔稀释警句 | 在金句前后穿插倒茶、掸灰、看窗外雨珠等琐碎动作。 | 防止连续格言触发过度用力扣分。 | 保证闲笔句占比 `>= 0.25`。 |
| 4. 审美与伦理错位 | 让角色把严肃的道德亏欠轻描淡写谈成一次品味失误。 | 精准呈现唯美主义背后的冷酷张力。 | 切忌由旁白直接批判。 |
| 5. 细节反照隐秘 | 借画框阴影、指尖微颤或茶水变凉泄露体面下的裂痕。 | 替代直白的心理恐慌描写。 | 以静制动，保持克制优雅。 |
| 6. 轻佻冷尾收束 | 用一句漫不经心的社交托词或换话题动作结束场景。 | 消除 AI 沉重道德警世收尾。 | 越轻描淡写，底下越发凉。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 世人总爱追求虚幻的美貌，却不知真正的丑陋藏在内心。所谓体面不过是虚伪的借口，最廉价的往往是人们的赞美。他站在画像前，深刻地意识到自己的灵魂已经腐朽，心中充满了无尽的悔恨。

After (王尔德 voice applied):

> 午后的斜光穿过高窗，落在茶几那只青瓷糖罐上。他用银匙轻轻搅动红茶，听见瓷壁发出一声极细的轻响，仿佛连午后的倦意都被惊动了。
> 「您今天看起来比上周清瘦了些，」客人靠在扶手椅里，慢条斯理地拂去袖口一点并不存在的灰尘，「可见过分操心良心问题，对气色实在没什么好处。」
> 他笑了笑，顺手将墙角那幅蒙着亚麻布的画框往阴影里推了半寸：「倒也不是良心，只是昨夜的香槟略微酸了些。您还要加一块方糖吗？」

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉连续三句格言警句（「世人总…所谓…最廉价…」） | 闲笔稀释警句 + 礼貌毒舌机锋 | 消除 `overtrying_penalty` 过度用力扣分 |
| 加入青瓷糖罐、银匙搅茶、拂袖口、推画框进阴影 | 客厅感官起场 + 细节反照隐秘 | 用具体沙龙闲笔撑起松弛呼吸感 |
| 结尾落在「您还要加一块方糖吗？」 | 轻佻冷尾收束 | 砍掉「灵魂腐朽」「无尽悔恨」说教 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
