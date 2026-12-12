# Skills vs 无 Skills A/B 验证框架（v8.2.6）

「装了 Skills 写得更好」不能停留在口头主张，必须通过 **同一原稿 × 同一模型 × 真人盲评** 验证。

## 一键实跑三步法（零外部依赖，兼容 DeepSeek / OpenAI / Anthropic / 本地 Ollama）

### 第 1 步：无 Key 干跑预检（检查 20 道跨作家题集与字数）

```bash
python3 -B ab_eval.py --dry-run --provider deepseek --limit 20
```

### 第 2 步：接入自有 API Key 批量生成两臂结果 + 随机打乱盲评问卷

```bash
# DeepSeek 示例
export DEEPSEEK_API_KEY="你的Key"
python3 -B ab_eval.py --live --provider deepseek --model deepseek-chat --limit 20 --out-dir ./ab_out_deepseek

# OpenAI 示例
export OPENAI_API_KEY="你的Key"
python3 -B ab_eval.py --live --provider openai --model gpt-4o-mini --limit 20 --out-dir ./ab_out_openai

# Anthropic 示例
export ANTHROPIC_API_KEY="你的Key"
python3 -B ab_eval.py --live --provider anthropic --model claude-3-5-sonnet-20241022 --limit 20 --out-dir ./ab_out_claude

# 本地 Ollama / 任意 OpenAI 兼容端点示例
python3 -B ab_eval.py --live --provider openai_compatible --base-url http://127.0.0.1:11434/v1/chat/completions --model qwen2.5:14b --limit 20 --out-dir ./ab_out_local
```

运行完成后会在 `--out-dir` 生成 4 个文件：
- `ab_live_results.json`：20 题完整两臂正文、耗时与表面指标。
- `ab_live_summary.md`：表面指标聚合表（词表参考分 / 命中数 / 情绪词密度）。
- `blind_review_quiz.md`：**版本 A / 版本 B 随机打乱的真人盲评问卷**（不含任何来源标签）。
- `blind_review_key.json`：独立答案键。

### 第 3 步：真人盲评填完 `A` / `B` / `TIE` 后一键计分（含双侧符号检验 p-value）

```bash
python3 -B ab_eval.py --score-blind \
  --quiz ./ab_out_deepseek/blind_review_quiz.md \
  --key ./ab_out_deepseek/blind_review_key.json
```

直接输出可贴入 `README.md` 的胜率统计表与双侧二项符号检验 `p-value`。
