# Voice Profile: Qian Zhongshu / 《围城》《人·兽·鬼》 (钱钟书文风)

A self-contained literary voice profile distilled from Qian Zhongshu's 《围城》《人·兽·鬼》. Core engine: **连珠妙喻讽刺、知识分子体面拆台与机智刻薄世态喜剧**.

## Fiction Route: Five Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 世俗妙喻戳虚荣 | 用极日常的物件（旧邮票、假药膏、发潮的饼干）去比喻体面人的学问、排场或爱情。 | 取代 AI 空洞的「他十分虚伪」。 | 每段最多 1–2 个妙喻，精准不堆砌。 |
| 2. 假体面饭局交锋 | 让两位看似客气的同行在敬酒、问学历、谈外文书名时暗暗较劲、彼此下套。 | 击穿直白吵架的职场/学界戏。 | 笑得越客气，刺越精准。 |
| 3. 主角自拆台式窝囊 | 主角刚在心里嘲笑完别人浅薄，下一秒自己就为了面子干了件同样蠢的事。 | 防止主角沦为高高在上的吐槽机器。 | 保留人性的滑稽真实感。 |
| 4. 婚姻/关系里的围城感 | 写清「未得时千方百计、既得后百无聊赖」的微妙心理落差，落到一顿吵架的饭菜或一只停摆的挂钟上。 | 替代抽象的情感剖析。 | 不替读者总结「婚姻就像围城」。 |
| 5. 钟声慢半拍式冷收束 | 在挂钟慢悠悠敲错点数、满桌残茶或主角一声无力的自嘲里收尾。 | 清零 AI 感悟人生尾句。 | 余味机智而微凉。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 系主任是一个非常虚伪的人，总喜欢炫耀自己的海外经历，其实并没有真才实学。聚会上大家表面上很客气，实际上互相看不起。主角看着这一切，心里感到十分讽刺，终于明白了学术圈的虚伪。

After (钱钟书 voice applied):

> 系主任说话总爱夹带两三个发不准音的英文词，仿佛嘴里镶了金牙，不张大点儿就怕别人不知道值钱。酒过三巡，他端着杯子拍了拍刚回国的周讲师的肩头，笑道：「年轻人有冲劲是好事，只是做学问不能光看洋书，还得懂得咱们这儿的火候。」
>
> 周讲师立刻赔出十二分谦卑的笑脸，顺手把手里那本刚印好的英文专著往桌角挪了半寸——恰好挪到系主任一低头就能看见烫金封面的位置。桌上几位副教授彼此交换了一个极体面的眼神，齐声夸起今天这道清蒸鲈鱼火候正好。只有坐在末座的小林埋头扒了两口白饭，心里正暗笑这群人装腔作势，一抬头瞧见系主任朝自己举杯，膝盖却比脑子快半拍，早已毕恭毕敬地站了起来。

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
