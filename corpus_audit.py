#!/usr/bin/env python3
"""Audit public-domain corpus excerpts (corpus/manifest.json), extract empirical
style fingerprints, score all verified excerpts with sepia_lint, and inject
empirical fingerprint blocks into verified authors' SKILL.md files.

Zero external dependencies.
"""

import argparse
import json
import math
import os
import re
import sys
from typing import Dict

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "ai_fixed"))
import config_loader  # noqa: E402
import sepia_lint  # noqa: E402


def _empirical_stats(text: str, lang: str) -> Dict[str, object]:
    if lang == "zh":
        sents = [s.strip() for s in re.split(r"[。！？!?]+", text) if len(s.strip()) >= 2]
        lengths = [len(re.sub(r"\s+", "", s)) for s in sents]
        unit = "字/句"
        quotes = re.findall(r"[「『“\"][^」』”\"]+[」』”\"]", text)
        total_len = max(1, len(re.sub(r"\s+", "", text)))
        dlg_ratio = round(sum(len(q) for q in quotes) / total_len * 100.0, 1)
        p1 = len(re.findall(r"我|余|吾", text))
        p3 = len(re.findall(r"他|她|伊|其", text))
        semi_dash = text.count("；") + text.count("——") + text.count("—")
        ex_q = text.count("！") + text.count("？") + text.count("!") + text.count("?")
        scale = max(1.0, total_len / 100.0)
    else:
        sents = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip().split()) >= 2]
        lengths = [len(s.split()) for s in sents]
        unit = "词/句"
        quotes = re.findall(r"[“\"][^”\"]+[”\"]", text)
        total_words = max(1, len(text.split()))
        dlg_ratio = round(sum(len(q.split()) for q in quotes) / total_words * 100.0, 1)
        p1 = len(re.findall(r"\b(I|me|my|mine|myself)\b", text))
        p3 = len(re.findall(r"\b(he|him|his|she|her|hers|they|them)\b", text, re.I))
        semi_dash = text.count(";") + text.count("--") + text.count("—")
        ex_q = text.count("!") + text.count("?")
        scale = max(1.0, total_words / 100.0)

    mean_l = round(sum(lengths) / len(lengths), 1) if lengths else 0.0
    var_l = sum((x - mean_l) ** 2 for x in lengths) / len(lengths) if lengths else 0.0
    std_l = round(math.sqrt(var_l), 1)
    max_l = max(lengths) if lengths else 0
    pov = "第一人称主导" if p1 > p3 * 1.2 else ("第三人称主导" if p3 > p1 * 1.2 else "第一/三人称混合")
    return {
        "unit": unit,
        "sentence_count": len(lengths),
        "sent_mean": mean_l,
        "sent_std": std_l,
        "sent_max": max_l,
        "dialogue_ratio_pct": dlg_ratio,
        "pov_signal": f"{pov}（第一人称={p1}次，第三人称={p3}次）",
        "semi_dash_per_100": round(semi_dash / scale, 2),
        "excl_quest_per_100": round(ex_q / scale, 2),
    }


def run_audit(inject_skills: bool = False) -> Dict[str, object]:
    mpath = os.path.join(ROOT, "corpus", "manifest.json")
    with open(mpath, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    author_reports = []
    all_excerpts = []
    anomalies = []
    unimpl_count = 0

    for rec in manifest["authors"]:
        if rec["status"] != "verified_pd":
            unimpl_count += 1
            author_reports.append(
                {
                    "slug": rec["slug"],
                    "author": rec["author"],
                    "work": rec["work"],
                    "status": "unimplemented_non_pd",
                    "reason": rec.get("reason", "非公版"),
                }
            )
            continue

        lang = rec["language"]
        combined_text = []
        ex_scores = []
        for ex in rec["excerpts"]:
            abs_p = os.path.join(ROOT, ex["file"])
            txt = sepia_lint.read_text(abs_p)
            combined_text.append(txt)
            row = {
                "slug": rec["slug"],
                "author": rec["author"],
                "file": ex["file"],
                "chapter": ex["chapter"],
                "source_url": ex["source_url"],
                "language": lang,
                "chars": len(txt),
            }
            if lang == "zh":
                sc = sepia_lint.compute_score(txt)
                dims = sc["dimensions"]
                row.update(
                    {
                        "lang_ai": dims["language"]["score"],
                        "character": dims["character"]["score"],
                        "plot": dims["plot"]["score"],
                        "narrative": dims["narrative"]["score"],
                        "overall_craft": sc["overall_craft"],
                    }
                )
                if sc["overall_craft"] < 65.0:
                    anomalies.append(
                        {
                            "file": ex["file"],
                            "author": rec["author"],
                            "overall_craft": sc["overall_craft"],
                            "reason": "中文经典文白夹杂句式与现代网文事件动词/对话词表存在体裁差异",
                        }
                    )
            else:
                row.update(
                    {
                        "lang_ai": None,
                        "character": None,
                        "plot": None,
                        "narrative": None,
                        "overall_craft": None,
                        "score_note": "N/A (非中文语料，不适用中文规则打分)",
                    }
                )
            ex_scores.append(row)
            all_excerpts.append(row)

        emp = _empirical_stats("\n".join(combined_text), lang)
        if lang == "zh":
            avg_craft = round(sum(r["overall_craft"] for r in ex_scores) / len(ex_scores), 1)
            avg_ai = round(sum(r["lang_ai"] for r in ex_scores) / len(ex_scores), 1)
        else:
            avg_craft = None
            avg_ai = None
        rep = {
            "slug": rec["slug"],
            "skill": rec["skill"],
            "author": rec["author"],
            "work": rec["work"],
            "status": "verified_pd",
            "language": lang,
            "translator": rec["translator"],
            "empirical": emp,
            "avg_lang_ai": avg_ai,
            "avg_overall_craft": avg_craft,
            "excerpts": ex_scores,
        }
        author_reports.append(rep)

        if inject_skills:
            _inject_skill_fingerprint(rep)

    result = {
        "version": f"v{config_loader.get_package_version()}",
        "total_authors": len(manifest["authors"]),
        "verified_pd_count": len(manifest["authors"]) - unimpl_count,
        "unimplemented_non_pd_count": unimpl_count,
        "total_verified_excerpts": len(all_excerpts),
        "authors": author_reports,
        "excerpts": all_excerpts,
        "low_score_anomalies": anomalies,
    }
    out_path = os.path.join(ROOT, "corpus_benchmark.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return result


def _inject_skill_fingerprint(rep: Dict[str, object]) -> None:
    skill_md = os.path.join(ROOT, "03-进阶Skills完整版", str(rep["skill"]), "SKILL.md")
    with open(skill_md, "r", encoding="utf-8") as f:
        content = f.read()

    marker = "## 原著实测指纹（v5.1.0 公版真文本重炼）"
    if marker in content:
        content = content[: content.index(marker)].rstrip() + "\n"

    emp = rep["empirical"]
    ex_lines = "\n".join(
        f"  - `{e['file']}`（{e['chapter']}，来源：`{e['source_url']}`）"
        for e in rep["excerpts"]
    )
    block = f"""
{marker}

- **抓取语料与译本标注**：{rep['work']}｜{rep['translator']}（以下统计均由 `corpus_audit.py` 直接从公版抓取文本计算，非脑补描述）
- **句长实测**：均值 `{emp['sent_mean']} {emp['unit']}`，标准差 `{emp['sent_std']}`，最长句 `{emp['sent_max']} {emp['unit']}`（样本句数 `{emp['sentence_count']}`）
- **对话占比**：`{emp['dialogue_ratio_pct']}%`
- **视角信号**：{emp['pov_signal']}
- **标点与节奏特征**：分号/破折号密度 `{emp['semi_dash_per_100']}` / 百单位；感叹/问号密度 `{emp['excl_quest_per_100']}` / 百单位
- **公版节选出处**：
{ex_lines}
"""
    with open(skill_md, "w", encoding="utf-8") as f:
        f.write(content.rstrip() + "\n" + block.lstrip("\n"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit public-domain corpus and inject empirical fingerprints.")
    parser.add_argument("--inject-skills", action="store_true", help="Write empirical fingerprints into verified SKILL.md files")
    args = parser.parse_args()

    res = run_audit(inject_skills=args.inject_skills)
    print(f"Verified PD authors: {res['verified_pd_count']}/20 ({res['total_verified_excerpts']} excerpts); Unimplemented non-PD: {res['unimplemented_non_pd_count']}/20")
    print(f"Low-score anomalies (<65 overall_craft): {len(res['low_score_anomalies'])}")
    print("\n| 作家 | 语种/译本 | 句长均值±标准差(最长) | 对话占比 | 视角信号 | 3段语言AI味均分 | 3段四维均分 |")
    print("| --- | --- | --- | ---: | --- | ---: | ---: |")
    for a in res["authors"]:
        if a["status"] != "verified_pd":
            print(f"| {a['author']} | 未实现（非公版） | — | — | — | — | — |")
            continue
        e = a["empirical"]
        ai_col = ("N/A (英文)" if a["language"] == "en" else f"N/A ({a['language']})") if a.get("avg_lang_ai") is None else f"{a['avg_lang_ai']:.1f}"
        craft_col = ("N/A (英文)" if a["language"] == "en" else f"N/A ({a['language']})") if a.get("avg_overall_craft") is None else f"{a['avg_overall_craft']:.1f}"
        print(
            f"| {a['author']} | {a['translator']} | {e['sent_mean']}±{e['sent_std']} (max {e['sent_max']}) {e['unit']} | "
            f"{e['dialogue_ratio_pct']}% | {e['pov_signal']} | {ai_col} | {craft_col} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
