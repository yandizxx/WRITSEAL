# Voice Profile: Agatha Christie / 《罗杰疑案》《无人生还》 (阿加莎·克里斯蒂文风（技法层，基于译本）)

A self-contained literary voice profile distilled from Agatha Christie's 《罗杰疑案》《无人生还》. Core engine: **公平线索埋设、日常闲聊误导与封闭社交场推理收网**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 人人皆藏小秘密 | 封闭场内 5–6 名嫌疑人各自隐瞒一件与命案无关的私丑（欠债、偷情、伪造），天然生成多层红鲱鱼。 | 取代「只有凶手鬼鬼祟祟」的低幼悬疑。 | 每个小秘密都必须合情合理且有交代。 |
| 2. 线索伪装成家常琐事 | 把关键物证（沾灰的鞋底、停摆的钟、多出的一只杯子）顺手埋在端茶或抱怨天气的闲笔里。 | 杜绝「他敏锐地注意到」式刻意高亮线索。 | 真线索与干扰项须保持同等笔墨。 |
| 3. 礼貌盘问套出微矛盾 | 侦探以温和聊天口吻重复核对时间点，让证人在无意间推翻自己的前一句口供。 | 替代审讯室咆哮逼供。 | 矛盾必须落到可核验的物理/时间事实上。 |
| 4. 视点盲区误导 | 利用叙述者的先入为主或礼节回避，让读者自己跳进错误假设。 | 不靠撒谎也能完成硬核反转。 | 回看前文必须句句属实无吃书。 |
| 5. 客厅收网逐层剥皮 | 集中全员先剥掉无辜者的小谎，再把最后那条被众人忽略的家常细节翻成铁证。 | 杜绝结尾凭空冒出神秘证人。 | 收网节奏须环环相扣、零废话。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 侦探经过缜密思考，终于发现了真相。他看着凶手，眼底闪过一丝锐利的光芒，空气仿佛凝固了。凶手深吸一口气，知道自己逃不掉了，于是把作案过程全部交代了出来。

After (阿加莎·克里斯蒂 voice applied):

> 客厅壁炉里的松木噼啪响了一声。周医生把空茶杯放回托盘，客气地提醒道：「九点十五分我亲眼看见老先生在书房拉窗帘，那会儿大雪刚停，院子里的灯还亮着。」
>
> 坐在靠窗位置的女管家忽然插了一句：「可院灯的开关下午就烧坏了，电工明早才来修。」周医生端杯的手顿了半秒，很快笑道：「许是我看花了眼，把二楼走廊的反光当成院灯了。」侦探没有反驳，只顺手翻开茶几上那本摊开的来客登记簿：「这倒不打紧。只是九点十分有人从后门进过书房，在波斯地毯边留了一道带煤灰的鞋印——而整栋宅子里，只有地窖锅炉房和诊所后院铺着蜂窝煤渣。」

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
