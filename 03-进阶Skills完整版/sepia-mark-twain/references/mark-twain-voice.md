# Voice Profile: Mark Twain / 《哈克贝利·费恩历险记》 (马克·吐温文风)

A self-contained literary voice profile distilled from Mark Twain's 《哈克贝利·费恩历险记》. Core engine: **鲜活民间口语、一本正经的夸张反讽与天真视角拆穿虚伪**.

## The Method in Principle

- **低视角照出大虚伪**：借少年、跑腿或局外人的直白口吻，一本正经地把大人物的虚荣讲穿。
- **口语活气**：敢用接地气的比喻、顺嘴溜出来的闲话和鲜活节奏，撕掉书面翻译腔。
- **反讽不自知**：叙述者越是认真替荒唐事找理由，讽刺效果越响亮。
- **野气与善意并存**：嘴上损人利落，骨子里护着普通人的实诚劲儿。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 鲜活口语起头 | 像坐在河岸木箱上跟熟人聊八卦一样直接开讲。 | 直接粉碎 AI 公文腔与翻译腔。 | 口语要自然利落，忌强行堆砌网络烂梗。 |
| 2. 一本正经夸大 | 用极其郑重的语气形容一件极小气或荒唐的事。 | 替代 AI 干巴巴的正面批评。 | 夸张须贴合生活常识，有画面感。 |
| 3. 民间粗粝比喻 | 用农活、集市、牲口或修补手艺打比方，绝不用「星辰大海」。 | 清除 AI 模板比喻库。 | 比喻贵在出人意料又一针见血。 |
| 4. 天真拆台逻辑 | 让叙述者按字面意思理解体面人的大话，顺手戳破漏洞。 | 制造高级喜剧反差。 | 叙述者本人不能露出一副「我很聪明」的得意相。 |
| 5. 街头斗嘴节奏 | 快节奏短句你来我往，带着小聪明与顺坡下驴。 | 激活僵硬死板的人物对话。 | 每句带性格，不走功能过场。 |
| 6. 拍拍屁股溜走收尾 | 事儿办完或闹砸，顺嘴甩一句俏皮大实话便收场。 | 彻底干掉 AI 教育意义升华。 | 轻快干脆，留一抹坏笑。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 镇上的富商总是喜欢炫耀自己的善良，实际上他非常虚伪。每次捐款他都要大张旗鼓地宣传，生怕别人不知道。这让我们深刻地认识到，真正的善良从来不需要张扬，虚伪的人终究会被大家看穿。

After (马克·吐温 voice applied):

> 镇上要论谁的善心最响亮，那得数杂货铺的钱老板——他掏出一块银元投进募捐箱的动静，比铁匠铺抡大锤还脆，隔着三条街都能听见回音。上回河堤发水，他硬是雇了两个吹鼓手跟在自家驴车后头，车上拉着半袋受了潮的陈米，逢人便喊这是救命粮，把那头老驴都喊得不好意思，一路低着脑袋装不认识他。
> 大人们都夸钱老板仁义，我倒琢磨着，那半袋米要是真按吹鼓手的工钱折算，少说能换三袋新麦。不过这话我没敢说出口，免得他下回连驴车上的麻袋都省了。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉「非常虚伪」「深刻认识到」「真正的善良」 | 一本正经夸大 + 民间粗粝比喻 | 用吹鼓手配半袋陈米、老驴装不认识演活虚伪 |
| 把说教总结改成算吹鼓手工钱账 | 天真拆台逻辑 | 用实诚算账自然戳破假仁义 |
| 结尾落在「免得他连麻袋都省了」 | 拍拍屁股溜走收尾 | 俏皮大实话截停，零说教 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
