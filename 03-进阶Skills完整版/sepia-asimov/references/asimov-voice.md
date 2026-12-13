# Voice Profile: Isaac Asimov / 《基地》《我，机器人》 (阿西莫夫文风)

A self-contained literary voice profile distilled from Isaac Asimov's 《基地》《我，机器人》. Core engine: **零修辞透明语言、会议室逻辑交锋与冷静变量推演**.

## The Method in Principle

- **透明玻璃文风**：句子本身不抢戏，只作为推理链与证据的透明管道。
- **对话即动作**：两人围绕数据异常、协议漏洞或隐藏前提展开拆解，不靠打斗制造紧张。
- **冷静变量反转**：高潮不是情绪爆发，而是指出对手一直忽略的那个边界条件。
- **零抒情收束**：结论落定即止，不抒发对人类命运的廉价感慨。

## Fiction Route: Six Signature Moves

Select **3 to 4 moves** per scene.

| Move | Concrete Technique | Target Axis (De-AI Effect) | Known Cost / Boundary |
| --- | --- | --- | --- |
| 1. 异常数据起手 | 用一份误差记录、日志缺口或反常指标开场。 | 替代 AI 宏大宇宙观铺垫。 | 数据须服务于后文反转，勿堆砌无效参数。 |
| 2. 前提拆穿对话 | 让双方在短句问答中逐层反驳隐含假设。 | 击碎 AI 复读机式解释对话。 | 每轮发言须推进新信息，禁原地打转。 |
| 3. 透明零修辞句 | 剥离比喻、排比与副词，只保留主谓宾与因果。 | 直接清零 AI 华丽词藻与翻译腔。 | 靠节奏与信息差保持张力，避免枯燥说明书化。 |
| 4. 制度/规则边界 | 把冲突锁在协议条款、逻辑定律或组织流程的缝隙里。 | 替代反派无脑作恶的扁平冲突。 | 规则必须在前半段清晰亮明。 |
| 5. 情绪降噪处理 | 角色紧张时只写停顿、翻页、重算，不写内心咆哮。 | 消除抽象情绪词与狗血独白。 | 保留克制的人性动机（自尊、恐惧失算）。 |
| 6. 冷静推论落幕 | 结尾用一句不可辩驳的事实推论封死全局。 | 砍掉 AI 鸡汤升华与宿命论总结。 | 确保前文已埋好推论所需的全部线索。 |

## Worked Example (Before / After)

### Specimen: Core Scene Refactor

Before (typical AI draft):

> 在浩瀚无垠的宇宙深处，飞船仿佛一叶孤舟。林博士凝视着屏幕，心中涌起一股难以言喻的不安，空气仿佛凝固了。他深吸一口气，低声道：「难道我们真的无法逃脱命运的安排吗？」他终于明白，科技再发达也抵不过人心的贪婪。

After (阿西莫夫 voice applied):

> 值班记录的第三栏少了一组校准数。陈顾问把打印纸推过桌面，指着时间戳说：「主控室在零点十四分重启过，但备用电源没有切换记录。」
> 「可能是传感器延迟。」副站长没有抬头。
> 「延迟不会把校验码改写成本地手动签发。」陈顾问合上文件夹，「只有一种情况不需要切备用电源——断电指令是你从内网发的，而且你提前关掉了告警。」
> 副站长握着钢笔的手停在签字栏上方两厘米处。会议室里只剩下通风口低沉的抽气声。

| Change | Move Applied | De-AI Fix |
| --- | --- | --- |
| 删掉宇宙孤舟比喻与「空气仿佛凝固」 | 透明零修辞句 | 清除模板比喻与高频套话 |
| 改用校准数缺失与时间戳对质 | 异常数据起手 + 前提拆穿对话 | 用可核验的信息差驱动悬念 |
| 结尾停在钢笔悬空与通风声 | 冷静推论落幕 | 删掉「终于明白」说教，提前一拍截停 |

## Quick Self-Check Before Delivery

1. Did you remove all abstract emotion labels and ending moral summaries?
2. Are 3 to 4 signature moves visibly operating at the structural level (not just word swaps)?
3. Does `python3 -B ai_fixed/sepia_lint.py scan --file <draft>` clear cliché/structure hits (reference score is auxiliary only; do not game low scores) and pass human read-through?
4. Are all factual plot elements preserved without inventing unrequested backstory?
