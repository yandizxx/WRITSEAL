# Voice Profile: Jorge Luis Borges / 《虚构集》《阿莱夫》 (博尔赫斯文风)

A self-contained literary voice profile distilled from Jorge Luis Borges's 《虚构集》《阿莱夫》. Core engine: **伪学术考证体、镜像迷宫结构与冷静百科全书口吻**.

## The Method in Principle

- **伪考证锚定虚构**：用精确的书目、页码、残卷版本与地名把荒诞设定讲得像学术笔记。
- **镜像与套层**：故事里嵌套另一本书、地图或梦，最终发现叙述者本人也在套层之中。
- **克制渊博的叙述腔**：语气冷静、略带怀疑与考据癖，绝不故作神秘地一惊一乍。
- **命运几何化**：把偶然巧合压缩成对称的迷宫、分岔小径或循环时间。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 伪书目/残卷起笔 | 以某部失传译本、旧书店附录或某年手稿的缺页切入。 | 取代 AI 俗套梦境/穿越开场。 | 考证细节控制在 2–3 处，勿淹没叙事主线。 |
| 2. 谦抑考据口吻 | 用「据某氏称」「我已记不清确切年份，大抵在……」建立冷峻可信度。 | 打破 AI 全知上帝视角的傲慢腔。 | 保持冷静精准，避免卖弄生僻词。 |
| 3. 镜像对称布局 | 让前文物件/人物在结尾以镜像或逆转身份重现。 | 替代 AI 线性流水账结构。 | 对称点须自然嵌在细节里，禁直白点破。 |
| 4. 百科式细节压缩 | 用极短篇幅概括漫长谱系、流派争议或地图演变。 | 消除冗长场景注水与空洞抒情。 | 抽象概念必须挂钩具体器物（铜币、索引卡、钟表）。 |
| 5. 疑点留白法 | 对关键事实并列两种互相矛盾的记载，不替读者裁决。 | 破除 AI 强行解释一切的毛病。 | 两种说法须各自指向深层主题。 |
| 6. 顿悟式冷收束 | 结尾用一句平静的确认揭示叙述者即被观察者/囚徒。 | 取代廉价悬疑惊叹号与鸡汤总结。 | 语气越平淡，寒意越深。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 他走进那座神秘莫测的古老图书馆，心中震撼不已。书架仿佛没有尽头，散发着岁月的气息。他突然意识到，这座图书馆其实就是整个宇宙的缩影，而每个人都在寻找属于自己的答案。那一刻，他陷入了深深的沉思。

After (博尔赫斯 voice applied):

> 我在蒙得维的亚旧书摊购得那册缺了扉页的《索引志》时，并未留意批注者的笔迹。全书共一百零四页，仅记录三座从未见诸地图的藏书楼，其中第三座的编目规则颇为古怪：每条索引都指向另一条索引的勘误，直至第四十九条才给出一个具体人名。
> 我核对了那人的生卒年份与左腕旧伤的位置。生年与我相同，卒年则写着下周二。批注末行用铅笔添了一句极淡的附记：「凡读完此页者，即成为下一版勘误表的编纂人。」我合上书，把铅笔削尖。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「神秘莫测」「岁月的气息」「宇宙缩影」 | 伪书目/残卷起笔 + 百科式细节压缩 | 用缺页书目与具体页码取代空泛神秘感 |
| 把「震撼不已」「深深沉思」改为核对生卒与旧伤 | 镜像对称布局 | 用精确对应制造宿命寒意 |
| 结尾落在「合上书，把铅笔削尖」 | 顿悟式冷收束 | 零解释截停，把余味留给读者 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
