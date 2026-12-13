# Voice Profile: Shen Congwen / 《边城》 (沈从文文风)

A self-contained literary voice profile distilled from Shen Congwen's 《边城》. Core engine: **湘西山水远景长流、光影水声感官与苍茫恒久的时间平视**.

## The Method in Principle

- **人与山水同构**：人物不是贴在风景前面的纸片，而是从渡口、溪水、竹林里自然长出来的。
- **舒缓流动句律**：偏爱从容绵长的流水句，让时间像河水一样平缓推开，区别于汪曾祺的错落短句吃食。
- **远观与恒久感**：常以微高、微远的镜头望向渡口、船夫与山谷，带出「人聚又散、河水常流」的苍茫。
- **克制哀婉不煽情**：悲欢离合都溶进暮色、水声与细雨里，不哭天抢地。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 山水远景定调 | 先写河面、白雾、竹林、渡口与山坳光影，再自然落到人影。 | 区别于 AI 廉价形容词风景，也与汪曾祺菜摊烟火区分。 | 风景须带时间流动感，非静止明信片。 |
| 2. 光影水声主通道 | 用碎亮、昏黄、深绿、细雨、桨声、水响构成感官底色。 | 替代抽象的「诗情画意」「宁静祥和」。 | 视觉与听觉为主，少写吃食味觉。 |
| 3. 舒缓流水长句 | 用逗号自然衔接动作、天气与人物神态，形成柔和绵长的语流。 | 建立沈从文独有句律（均值约 38–55 字）。 | 长句内部节奏须清晰，禁堆砌翻译腔连词。 |
| 4. 远观无名人物距离 | 多用「老人」「姑娘」「渡船夫」等素朴称谓，保持微远温柔的距离。 | 避免现代都市熟人调侃腔。 | 动作朴素克制，少密集街头斗嘴。 |
| 5. 苍茫时间对照 | 把眼前一瞬的等待或告别，放进「河水东流、年年如此」的恒常里。 | 替代 AI 廉价的「时光飞逝」感叹。 | 点染一笔即可，忌空洞抒情。 |
| 6. 暮色水声余韵收尾 | 人在岸边或船头站着，天色暗下去，水声照旧响着。 | 砍掉 AI 悲情总结，留下绵长余味。 | 不交代最终结局，保留开放留白。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 傍晚的湘西风景如画，河水波光粼粼，美得令人陶醉。姑娘站在渡口等了很久，心里感到无比失落和悲伤。她望着远方，终于明白有些人错过了就是一辈子，泪水忍不住滑落脸颊。

After (沈从文 voice applied):

> 落日沉到西边山坳后头时，河面上便浮起一层极淡的白雾，渡口那棵老黄桷树的影子斜斜投在水里，被下游来的木船搅得碎亮一片，过不多久又慢慢合拢，仿佛方才并不曾有谁经过。
> 姑娘坐在石码头最末一级青石上，手里捏着半截折断的芦苇，看对面高岸上最后一盏菜油灯亮起来，昏黄的光晕在细雨里缩成小小的一团。溪水拍打着系船的木桩，一下一下，响得既不急也不缓，像这山谷里千年万年都如此流着的水声一般，并不因岸上多了一个等候的人，便肯稍稍停住半刻。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「风景如画」「波光粼粼」「无比失落悲伤」 | 山水远景定调 + 光影水声主通道 | 用白雾、黄桷树影、菜油灯、木桩水声替代抽象形容 |
| 用舒缓绵长句式写石码头与芦苇 | 舒缓流水长句 + 远观无名人物距离 | 在 6 维近亲区分中明确拉升与汪曾祺的区分度 |
| 结尾停在「水声并不因等候的人停住半刻」 | 苍茫时间对照 + 暮色水声余韵收尾 | 彻底删除「终于明白」「泪水滑落」 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
