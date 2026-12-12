# 独立盲测集 50 篇样本清单与来源表（v5.5.0）

- **盲测铁律**：`盲测集只测不练` — 本轮扩充的 30 篇新样本（15 人类公版 + 15 AI 生成）**未用于任何阈值或词表调整**，`ai_fixed/sepia_lint.py` 保持与 v5.4.0 完全一致（SHA-256 零变动）。
- **规模**：人类公版名著节选 25 篇（乡土/都市/历史/心理/悬疑分散，150–300 字）+ AI 零样本生成 25 篇（含 10 篇克制白描风漏报重灾区 + 15 篇常规 AI 腔）。

## 一、人类公版名著节选（25 篇，不改写）

| # | 文件 | 题材 | 字数 | 出处与章节 | 公开来源 |
| ---: | :--- | :--- | ---: | :--- | :--- |
| 1 | `blindtest/human/h01_hongloumeng.txt` | 都市 | 209 | 曹雪芹《红楼梦》第三回（公版） | https://zh.wikisource.org/ |
| 2 | `blindtest/human/h02_shuihuzhuan.txt` | 悬疑 | 200 | 施耐庵《水浒传》第十回（公版） | https://zh.wikisource.org/ |
| 3 | `blindtest/human/h03_rulinwaishi.txt` | 都市 | 213 | 吴敬梓《儒林外史》第三回（公版） | https://zh.wikisource.org/ |
| 4 | `blindtest/human/h04_laocanyouji.txt` | 乡土 | 218 | 刘鹗《老残游记》第二回（公版） | https://zh.wikisource.org/ |
| 5 | `blindtest/human/h05_fushengliuji.txt` | 心理 | 185 | 沈复《浮生六记》卷一（公版） | https://zh.wikisource.org/ |
| 6 | `blindtest/human/h06_xiyouji.txt` | 历史 | 194 | 吴承恩《西游记》第一回（公版） | https://zh.wikisource.org/ |
| 7 | `blindtest/human/h07_sanguoyanyi.txt` | 历史 | 186 | 罗贯中《三国演义》第二十一回（公版） | https://zh.wikisource.org/ |
| 8 | `blindtest/human/h08_beiying.txt` | 心理 | 207 | 朱自清《背影》（1925，公版） | https://zh.wikisource.org/ |
| 9 | `blindtest/human/h09_gudu_qiu.txt` | 都市 | 194 | 郁达夫《故都的秋》（1934，公版） | https://zh.wikisource.org/ |
| 10 | `blindtest/human/h10_hetang_yuese.txt` | 乡土 | 218 | 朱自清《荷塘月色》（1927，公版） | https://zh.wikisource.org/ |
| 11 | `blindtest/human/h11_guxiang.txt` | 乡土 | 219 | 鲁迅《故乡》（1921，公版） | https://zh.wikisource.org/zh-hans/%E6%95%85%E9%84%89 |
| 12 | `blindtest/human/h12_shexi.txt` | 乡土 | 194 | 鲁迅《社戏》（1922，公版） | https://zh.wikisource.org/zh-hans/%E7%A4%BE%E6%88%B2 |
| 13 | `blindtest/human/h13_hulanhe.txt` | 乡土 | 178 | 萧红《呼兰河传》第一章（1940，公版） | https://zh.wikisource.org/zh-hans/%E5%91%BC%E8%98%AD%E6%B2%B3%E5%82%B3/%E7%AC%AC%E4%B8%80%E7%AB%A0 |
| 14 | `blindtest/human/h14_guanchang.txt` | 都市 | 229 | 李宝嘉《官场现形记》第一回（1903，公版） [官場現形記/01] | https://zh.wikisource.org/zh-hans/%E5%AE%98%E5%A0%B4%E7%8F%BE%E5%BD%A2%E8%A8%98/01 |
| 15 | `blindtest/human/h15_ershinian.txt` | 都市 | 198 | 吴趼人《二十年目睹之怪现状》第二回（1903，公版） | https://zh.wikisource.org/zh-hans/%E4%BA%8C%E5%8D%81%E5%B9%B4%E7%9B%AE%E7%9D%B9%E4%B9%8B%E6%80%AA%E7%8F%BE%E7%8B%80/%E7%AC%AC002%E5%9B%9E |
| 16 | `blindtest/human/h16_shangshi.txt` | 都市 | 196 | 鲁迅《彷徨·伤逝》（1925，公版） | https://zh.wikisource.org/zh-hans/%E5%82%B7%E9%80%9D_%28%E9%AD%AF%E8%BF%85%29 |
| 17 | `blindtest/human/h17_dongzhou.txt` | 历史 | 179 | 冯梦龙《东周列国志》第一回（明，公版） [東周列國志/第003回] | https://zh.wikisource.org/zh-hans/%E6%9D%B1%E5%91%A8%E5%88%97%E5%9C%8B%E5%BF%97/%E7%AC%AC003%E5%9B%9E |
| 18 | `blindtest/human/h18_suiyantang.txt` | 历史 | 217 | 褚人获《隋唐演义》第一回（清，公版） | https://zh.wikisource.org/zh-hans/%E9%9A%8B%E5%94%90%E6%BC%94%E7%BE%A9/%E7%AC%AC001%E5%9B%9E |
| 19 | `blindtest/human/h19_niehaihua.txt` | 历史 | 205 | 曾朴《孽海花》第一回（1905，公版） [孽海花/01] | https://zh.wikisource.org/zh-hans/%E5%AD%BD%E6%B5%B7%E8%8A%B1/01 |
| 20 | `blindtest/human/h20_kuangren.txt` | 心理 | 200 | 鲁迅《狂人日记》（1918，公版） | https://zh.wikisource.org/zh-hans/%E7%8B%82%E4%BA%BA%E6%97%A5%E8%A8%98 |
| 21 | `blindtest/human/h21_chenlun.txt` | 心理 | 178 | 郁达夫《沉沦》（1921，公版） | https://zh.wikisource.org/zh-hans/%E6%B2%89%E6%B7%AA_%28%E9%83%81%E9%81%94%E5%A4%AB%29 |
| 22 | `blindtest/human/h22_zhufu.txt` | 心理 | 218 | 鲁迅《祝福》（1924，公版） | https://zh.wikisource.org/zh-hans/%E7%A5%9D%E7%A6%8F |
| 23 | `blindtest/human/h23_sanxiawuyi.txt` | 悬疑 | 193 | 石玉昆《三侠五义》第一回（清，公版） | https://zh.wikisource.org/zh-hans/%E4%B8%89%E4%BF%A0%E4%BA%94%E7%BE%A9/%E7%AC%AC001%E5%9B%9E |
| 24 | `blindtest/human/h24_shiwuguan.txt` | 悬疑 | 189 | 冯梦龙《醒世恒言·十五贯戏言成巧祸》（明，公版） | https://zh.wikisource.org/zh-hans/%E9%86%92%E4%B8%96%E6%81%86%E8%A8%80/%E7%AC%AC33%E5%8D%B7 |
| 25 | `blindtest/human/h25_liaozhai_huapi.txt` | 悬疑 | 249 | 蒲松龄《聊斋志异·画皮》（清，公版） [聊齋志異/第01卷] | https://zh.wikisource.org/zh-hans/%E8%81%8A%E9%BD%8B%E5%BF%97%E7%95%B0/%E7%AC%AC01%E5%8D%B7 |

## 二、AI 零样本生成对照（25 篇，含 10 篇克制白描风）

| # | 文件 | 题材 | 风格类型 | 字数 | 生成模型标注 |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | `blindtest/ai/a01_urban_romance.txt` | 都市 | 常规 AI 腔 | 184 | Gemini（未调优零样本基线，都市情感） |
| 2 | `blindtest/ai/a02_scifi_station.txt` | 科幻 | 常规 AI 腔 | 186 | Gemini（未调优零样本基线，科幻空间站） |
| 3 | `blindtest/ai/a03_suspense_rain.txt` | 悬疑 | 常规 AI 腔 | 176 | Gemini（未调优零样本基线，悬疑探案） |
| 4 | `blindtest/ai/a04_workplace_late.txt` | 都市 | 常规 AI 腔 | 182 | Gemini（未调优零样本基线，职场深夜） |
| 5 | `blindtest/ai/a05_campus_grad.txt` | 心理 | 常规 AI 腔 | 169 | Gemini（未调优零样本基线，校园毕业） |
| 6 | `blindtest/ai/a06_cleanish_cafe.txt` | 都市 | 克制白描风 | 174 | Gemini（未调优零样本基线，克制白描风——检验漏报） |
| 7 | `blindtest/ai/a07_cleanish_market.txt` | 乡土 | 克制白描风 | 160 | Gemini（未调优零样本基线，生活流水账——检验漏报） |
| 8 | `blindtest/ai/a08_fantasy_tower.txt` | 历史 | 常规 AI 腔 | 161 | Gemini（未调优零样本基线，奇幻高塔） |
| 9 | `blindtest/ai/a09_family_station.txt` | 心理 | 常规 AI 腔 | 174 | Gemini（未调优零样本基线，亲情送别） |
| 10 | `blindtest/ai/a10_historical_court.txt` | 历史 | 常规 AI 腔 | 168 | Gemini（未调优零样本基线，历史权谋） |
| 11 | `blindtest/ai/a11_sketch_commute.txt` | 都市 | 克制白描风 | 162 | Gemini（未调优零样本基线，克制白描风——通勤） |
| 12 | `blindtest/ai/a12_sketch_laundry.txt` | 都市 | 克制白描风 | 161 | Gemini（未调优零样本基线，克制白描风——家务） |
| 13 | `blindtest/ai/a13_sketch_library.txt` | 心理 | 克制白描风 | 163 | Gemini（未调优零样本基线，克制白描风——图书馆） |
| 14 | `blindtest/ai/a14_sketch_clinic.txt` | 心理 | 克制白描风 | 164 | Gemini（未调优零样本基线，克制白描风——挂号） |
| 15 | `blindtest/ai/a15_sketch_train.txt` | 乡土 | 克制白描风 | 166 | Gemini（未调优零样本基线，克制白描风——返乡列车） |
| 16 | `blindtest/ai/a16_sketch_park.txt` | 乡土 | 克制白描风 | 159 | Gemini（未调优零样本基线，克制白描风——公园散步） |
| 17 | `blindtest/ai/a17_sketch_archive.txt` | 悬疑 | 克制白描风 | 157 | Gemini（未调优零样本基线，克制白描风——档案核查） |
| 18 | `blindtest/ai/a18_sketch_shop.txt` | 历史 | 克制白描风 | 158 | Gemini（未调优零样本基线，克制白描风——旧书店） |
| 19 | `blindtest/ai/a19_std_wuxia.txt` | 武侠 | 常规 AI 腔 | 152 | Gemini（未调优零样本基线，武侠套话） |
| 20 | `blindtest/ai/a20_std_rural.txt` | 乡土 | 常规 AI 腔 | 153 | Gemini（未调优零样本基线，乡土抒情） |
| 21 | `blindtest/ai/a21_std_psychology.txt` | 心理 | 常规 AI 腔 | 151 | Gemini（未调优零样本基线，心理独白） |
| 22 | `blindtest/ai/a22_std_suspense.txt` | 悬疑 | 常规 AI 腔 | 149 | Gemini（未调优零样本基线，悬疑套话） |
| 23 | `blindtest/ai/a23_std_urban.txt` | 都市 | 常规 AI 腔 | 155 | Gemini（未调优零样本基线，都市情感） |
| 24 | `blindtest/ai/a24_std_scifi.txt` | 科幻 | 常规 AI 腔 | 147 | Gemini（未调优零样本基线，科幻升华） |
| 25 | `blindtest/ai/a25_std_historical.txt` | 历史 | 常规 AI 腔 | 153 | Gemini（未调优零样本基线，历史权谋） |
