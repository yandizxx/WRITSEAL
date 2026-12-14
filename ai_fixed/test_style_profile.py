#!/usr/bin/env python3
"""Unit tests for WRITSEAL v8.11.0 6-Dimensional Author Style Profile & Windowed Flat-Sketch Advisory."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ai_fixed import pipeline, style_profile


class TestAuthorStyleProfileV811(unittest.TestCase):
    """Verify 6-dim profile extraction, windowed flat-sketch advisory, baseline protection & CLI."""

    def test_01_extract_six_metrics_and_dialogue_js_divergence(self) -> None:
        text = (
            "林深说道：“你把昨天的账本、铜怀表和公证回执全放在铁柜里了吗？明早九点前必须核对完。”\n"
            "陈明冷声道：“茶馆后门冷得发涩，油烟味呛人，我只管烧水擦桌，不管你那些纸面数字。”\n"
            "窗外铁锈味很重，瓷碟磕在方桌上发出一声闷响。其实这意味着双方早已失去信任。\n"
        )
        prof = style_profile.extract_style_profile([text])
        for key in (
            "sentence_length_cv",
            "sentence_length_entropy",
            "dialogue_ratio",
            "sensory_density",
            "narrator_explanation_ratio",
            "lexical_diversity",
            "dialogue_js_divergence",
            "comma_cadence_std",
        ):
            self.assertIn(key, prof)
        self.assertGreater(prof["dialogue_ratio"], 0.2)
        self.assertGreater(prof["sensory_density"], 0.0)
        self.assertGreater(prof["narrator_explanation_ratio"], 0.0)
        self.assertIsNotNone(prof["dialogue_js_divergence"])
        self.assertGreater(prof["dialogue_js_divergence"], 0.3)

    def test_02_windowed_flat_sketch_advisory_triggers_and_baseline_suppresses(self) -> None:
        flat_draft = (
            "周明早上七点准时走出公寓大楼，沿着马路走到地铁站口刷卡进站，在站台黄线后面等待列车进站。"
            "列车到站后他走入车厢站定，双手扶着扶手看向车门玻璃，经过六站后在商务区站下车出站。"
            "走出地铁口后他在便利店买了面包，提着袋子穿过斑马线走进写字楼，乘坐电梯到达十二层工位。"
            "坐下后他打开电脑查看工作邮件，整理完当天的会议日程清单，又起身去茶水间倒了一杯温水。"
        )
        adv_default = style_profile.detect_flat_sketch_advisory(flat_draft)
        self.assertTrue(adv_default["advisory_only"])
        self.assertTrue(adv_default["triggered"])
        self.assertFalse(adv_default["suppressed_by_baseline"])
        self.assertGreaterEqual(adv_default["flagged_windows"], 1)

        # Minimalist human author baseline suppresses flat-sketch false positive
        minimalist_baseline = style_profile.extract_style_profile([flat_draft])
        cmp_res = style_profile.compare_against_author_baseline(flat_draft, minimalist_baseline)
        self.assertTrue(cmp_res["flat_sketch_advisory"]["suppressed_by_baseline"])
        self.assertFalse(cmp_res["flat_sketch_advisory"]["triggered"])
        self.assertFalse(cmp_res["style_drift_flagged"])

    def test_03_blind_benchmark_advisory_recall_above_60_and_zero_human_guard_fp(self) -> None:
        root = Path(__file__).resolve().parent.parent
        blind_json = root / "blind_benchmark.json"
        if not blind_json.is_file():
            self.skipTest("blind_benchmark.json not present")
        b = json.loads(blind_json.read_text(encoding="utf-8"))
        for human_group in ("human_samples", "guard_webnovel_samples", "guard_business_samples"):
            for row in b[human_group]:
                txt = (root / row["file"]).read_text(encoding="utf-8")
                adv = style_profile.detect_flat_sketch_advisory(txt)
                self.assertFalse(adv["triggered"], f"Human guard FP on {row['file']}: {adv}")
        ai_rows = b["ai_samples"]
        recalled = 0
        for row in ai_rows:
            txt = (root / row["file"]).read_text(encoding="utf-8")
            if row["flagged_as_ai"] or style_profile.detect_flat_sketch_advisory(txt)["triggered"]:
                recalled += 1
        recall_rate = recalled / float(len(ai_rows))
        self.assertGreater(recall_rate, 0.60, f"Expected advisory recall > 0.60, got {recalled}/{len(ai_rows)}")

    def test_04_cli_profile_build_and_check_author_profile_non_blocking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ref_dir = Path(tmp) / "ref_works"
            ref_dir.mkdir()
            (ref_dir / "ch01.txt").write_text(
                "林深说道：“你把铜怀表放哪儿了？”陈明冷声道：“茶馆门槛边冷得发涩，自己找。”\n",
                encoding="utf-8",
            )
            prof_path = Path(tmp) / "author_profile.json"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_p = pipeline.main(["profile", "--dir", str(ref_dir), "--out", str(prof_path)])
            self.assertEqual(rc_p, 0)
            self.assertTrue(prof_path.is_file())

            draft_dir = Path(tmp) / "drafts"
            draft_dir.mkdir()
            (draft_dir / "ch01.txt").write_text(
                "周明早上七点准时走出公寓大楼，沿着马路走到地铁站口刷卡进站，在站台黄线后面等待列车进站。"
                "列车到站后他走入车厢站定，双手扶着扶手看向车门玻璃，经过六站后在商务区站下车出站。"
                "走出地铁口后他在便利店买了面包，提着袋子穿过斑马线走进写字楼，乘坐电梯到达十二层工位。"
                "坐下后他打开电脑查看工作邮件，整理完当天的会议日程清单，又起身去茶水间倒了一杯温水。\n",
                encoding="utf-8",
            )
            rep = pipeline.run_pipeline_check(str(draft_dir), author_profile=str(prof_path))
            self.assertIn("style_profile", rep)
            self.assertIn("baseline_comparison", rep["style_profile"])
            self.assertTrue(rep["style_profile"]["flat_sketch_advisory"]["triggered"])
            # Advisory only: must NOT trigger strict_failed
            self.assertFalse(rep["summary"]["strict_failed"])



    def test_05_corrupt_profile_rejected_and_tail_window_covered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "invalid_profile.json"
            p.write_text(json.dumps({
                "sentence_length_cv": "not_a_number",
                "sentence_length_entropy": 1.0,
                "dialogue_ratio": 0.1,
                "sensory_density": 1.0,
                "narrator_explanation_ratio": 0.0,
                "lexical_diversity": 0.6,
                "comma_cadence_std": 0.5,
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                style_profile.load_style_profile(str(p))

        # 8 sentences with window=5, step=2 must cover 3 windows including the tail window
        eight_sents = "。".join([
            "周明早上七点准时走出公寓大楼，沿着马路走到地铁站口刷卡进站，在站台黄线后面等待列车进站",
            "列车到站后他走入车厢站定，双手扶着扶手看向车门玻璃，经过六站后在商务区站下车出站",
            "走出地铁口后他在便利店买了面包，提着袋子穿过斑马线走进写字楼，乘坐电梯到达十二层工位",
            "坐下后他打开电脑查看工作邮件，整理完当天的会议日程清单，又起身去茶水间倒了一杯温水",
            "上午十点他带着笔记本走进会议室，听完项目进度汇报后记录要点，散会后回到工位整理纪要",
            "中午十二点他在楼下食堂吃了米饭，饭后沿着园区步道走了十来分钟，回到办公区稍微休息片刻",
            "下午两点他继续核对报表里的数字，把修改后的文件发给对接同事，顺手整理了桌上的票据",
            "傍晚六点他关掉电脑背起双肩包，乘坐电梯下楼走出写字楼大门，沿着原路返回地铁站回家",
        ]) + "。"
        adv = style_profile.detect_flat_sketch_advisory(eight_sents, window_sents=5)
        self.assertEqual(adv["total_windows"], 3)
        self.assertTrue(adv["triggered"])

    def test_06_sensory_rich_human_quote_resistance_post_speaker_and_multichapter(self) -> None:
        rich_human = (
            "傍晚的细雨落在青石板上，泛起一层微凉的湿雾。"
            "街角茶铺的热气漫过木格窗，带着焦苦的焙茶味。"
            "老人端起缺口的青瓷杯，粗糙的指腹摩挲着杯沿。"
            "檐下铁铃在风里咯吱作响，雨水顺着锈蚀的瓦槽滴答滑落。"
            "远处老槐树的枝叶被风吹得沙沙摇晃，昏暗的灯光照亮了湿漉漉的门廊。"
            "他把滚烫的茶水咽下去，喉头一阵发涩，油烟和霉味在巷口慢慢散开。"
        )
        self.assertFalse(style_profile.detect_flat_sketch_advisory(rich_human)["triggered"])

        a11 = (Path(__file__).resolve().parent.parent / "blindtest/ai/a11_sketch_commute.txt").read_text(encoding="utf-8")
        self.assertTrue(style_profile.detect_flat_sketch_advisory(a11.replace("。", "，“快走吧”。", 1))["triggered"])
        self.assertTrue(style_profile.detect_flat_sketch_advisory(a11.replace("他", "我", 1))["triggered"])

        # Post-quote speaker attribution and adverbial speech tags
        dlg_text = (
            "“你真的要去公证处吗？”林深问道。\n"
            "“废话，账本和钥匙都在那里。”陈明答道。\n"
            "林深冷冷地说道：“那就别再拖延时间了。”\n"
            "陈明慢慢地答道：“我早就准备好了。”\n"
        )
        prof = style_profile.extract_style_profile([dlg_text])
        self.assertIsNotNone(prof["dialogue_js_divergence"])

        # Hemingway-style dialogued minimalist baseline suppresses flat-sketch
        hemingway_base = {
            "sentence_length_cv": 0.22,
            "sentence_length_entropy": 1.2,
            "dialogue_ratio": 0.35,
            "sensory_density": 1.2,
            "narrator_explanation_ratio": 0.0,
            "lexical_diversity": 0.65,
            "comma_cadence_std": 0.6,
        }
        self.assertTrue(style_profile.detect_flat_sketch_advisory(a11, baseline_profile=hemingway_base)["suppressed_by_baseline"])

        # Multi-chapter pipeline detects Ch.1 flat-sketch even when Ch.2 is clean, and text output prints style info
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chs"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(a11, encoding="utf-8")
            (cdir / "ch02.txt").write_text(rich_human, encoding="utf-8")
            rep = pipeline.run_pipeline_check(str(cdir))
            self.assertTrue(rep["style_profile"]["flat_sketch_advisory"]["triggered"])
            self.assertIn("ch01.txt", rep["style_profile"]["flat_sketch_advisory"]["flagged_chapters"])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                pipeline.main(["check", "--dir", str(cdir)])
            self.assertIn("文风基线画像", buf.getvalue())

    def test_07_excl_q_guard_blank_profile_dir_and_multichapter_metrics(self) -> None:
        # Exclamatory / interrogative prose must NOT trigger flat-sketch advisory
        exclam = (
            "陈明今天中午到底去了城西那个偏僻的地方吗？"
            "他为什么连提前说明一下具体情况都做不到呢！"
            "难道所有人都要在这里干等他整整两个小时吗？"
            "林深这回实在没办法继续保持刚才的冷静了！"
            "周建难道不清楚拖延下去会带来什么后果吗？"
            "大家现在必须立刻做出决定不能再拖延了！"
        )
        self.assertFalse(style_profile.detect_flat_sketch_advisory(exclam)["triggered"])

        # Blank/whitespace directory must exit 2 in writseal profile
        with tempfile.TemporaryDirectory() as tmp:
            bdir = Path(tmp) / "blank"
            bdir.mkdir()
            (bdir / "ch01.txt").write_text("   \n\t  ", encoding="utf-8")
            with self.assertRaises(ValueError):
                style_profile.build_profile_from_dir(str(bdir))
            rc = pipeline.main(["profile", "--dir", str(bdir)])
            self.assertEqual(rc, 2)

        # Multi-chapter flat_sketch_advisory must carry non-zero metrics when Ch.1 triggers and Ch.2 is clean
        a11 = (Path(__file__).resolve().parent.parent / "blindtest/ai/a11_sketch_commute.txt").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chs2"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text(a11, encoding="utf-8")
            (cdir / "ch02.txt").write_text(exclam, encoding="utf-8")
            rep = pipeline.run_pipeline_check(str(cdir))
            fsa = rep["style_profile"]["flat_sketch_advisory"]
            self.assertTrue(fsa["triggered"])
            self.assertGreater(fsa["flagged_windows"], 0)
            self.assertIsNotNone(fsa["min_cv"])

    def test_08_scene_baselines_classify_dialogue_action_interior_description(self):
        sample = (
            "林深说道：“你真确定今晚要进老宅吗？”陈明答道：“账本还在里面，不去不行。”\n"
            "他猛地拔出短刀，闪身撞开木门，一把格挡住劈来的铁棍，翻身跃起踹翻桌案。\n"
            "他心里反复思索着刚才的话，暗想这件事一定另有隐情，犹豫了半晌仍觉得不对劲。\n"
            "青石板路泛着潮湿的微光，屋檐滴答落下雨水，巷口老槐树在风里沙沙作响。"
        )
        prof = style_profile.extract_style_profile([sample])
        self.assertEqual(prof["schema_version"], "1.1")
        sb = prof["scene_baselines"]
        for scene in ("dialogue", "action", "interior", "description"):
            self.assertIn(scene, sb, f"Missing scene baseline {scene}: {sb}")
            self.assertGreaterEqual(sb[scene]["paragraph_count"], 1)

    def test_09_character_dialogue_profiles_and_homogeneity_advisory(self):
        diverse = (
            "林深说道：“账本在哪？”林深问道：“你藏了吗？”\n"
            "陈明笑道：“哎呀，急什么嘛，咱们慢慢喝茶聊啊，天塌下来有高个子顶着呢！”"
            "陈明答道：“哈哈哈，那本破账本早就烧成灰啦，你现在找也没用哦！”"
        )
        prof_div = style_profile.extract_style_profile([diverse])
        cp = prof_div["character_dialogue_profiles"]
        self.assertIn("林深", cp)
        self.assertIn("陈明", cp)
        self.assertEqual(cp["林深"]["utterance_count"], 2)
        self.assertGreater(cp["林深"]["question_ratio"], cp["陈明"]["question_ratio"])
        self.assertGreater(cp["陈明"]["modal_particle_ratio"], cp["林深"]["modal_particle_ratio"])
        self.assertFalse(prof_div["dialogue_homogeneity_advisory"]["triggered"])

        uniform = (
            "林深说道：“我们必须尽快调查这件事。”林深说道：“我们必须尽快查明这个真相。”\n"
            "陈明说道：“我们必须尽快调查这件事。”陈明说道：“我们必须尽快查明这个真相。”"
        )
        prof_uni = style_profile.extract_style_profile([uniform])
        self.assertTrue(prof_uni["dialogue_homogeneity_advisory"]["triggered"])

    def test_10_intentional_style_shift_marker_exempts_drift_and_flat_sketch(self):
        rich_base = style_profile.extract_style_profile([
            "雨点敲打铁皮棚顶，腥冷的河风裹着油烟味灌进巷口。老陈眯起眼，把发黄的账本拍在粗糙木桌上，笑道：“这笔账，今天得算清！”" * 4
        ])
        flat_draft = (
            "<!-- writseal: intentional_style_shift -->\n"
            + ("林深沿着长街向前走了十步，停在路口看了看周围的情况。陈明站在对面没有说话，转身走向旁边的巷子。") * 8
        )
        cmp_res = style_profile.compare_against_author_baseline(flat_draft, rich_base)
        self.assertTrue(cmp_res["intentional_shift_exempted"])
        self.assertFalse(cmp_res["style_drift_flagged"])
        self.assertFalse(cmp_res["flat_sketch_advisory"]["triggered"])


    def test_11_v241_intentional_shift_per_chapter_and_flat_sketch_direct(self):
        a11 = (Path(__file__).resolve().parent.parent / "blindtest/ai/a11_sketch_commute.txt").read_text(encoding="utf-8")
        # Direct detect_flat_sketch_advisory honors intentional marker
        marked = "<!-- writseal: intentional_style_shift -->\n" + a11
        adv = style_profile.detect_flat_sketch_advisory(marked)
        self.assertFalse(adv["triggered"])
        self.assertTrue(adv["suppressed_by_intentional_shift"])

        # Multi-chapter: marking ONLY ch01 must NOT exempt whole-book baseline_comparison
        rich_human = (
            "青石板路泛着潮湿的微光，屋檐滴答落下雨水，巷口老槐树在风里沙沙作响。\n"
            "林深说道：“你真确定今晚要进老宅吗？”陈明答道：“账本还在里面，不去不行！”\n"
            "他猛地拔出短刀，闪身撞开木门，风声呼啸着灌进冰凉的院落。"
        )
        with tempfile.TemporaryDirectory(prefix="writseal_shift_scope_") as td:
            ref_dir = Path(td) / "ref"
            ref_dir.mkdir()
            (ref_dir / "r1.txt").write_text(rich_human * 3, encoding="utf-8")
            prof_path = str(Path(td) / "author.json")
            style_profile.save_style_profile(style_profile.build_profile_from_dir(str(ref_dir)), prof_path)

            ch_dir = Path(td) / "chs"
            ch_dir.mkdir()
            (ch_dir / "ch01.txt").write_text(marked, encoding="utf-8")
            (ch_dir / "ch02.txt").write_text(a11, encoding="utf-8")
            rep = pipeline.run_pipeline_check(str(ch_dir), author_profile=prof_path)
            bc = rep["style_profile"]["baseline_comparison"]
            self.assertFalse(bc["intentional_shift_exempted"])
            self.assertEqual(bc["intentional_shift_chapters"], ["ch01.txt"])

    def test_12_v241_speaker_pronoun_filter_and_newline_sentence_split(self):
        txt = (
            "他冷冷地说：“不要再靠近了。”\n"
            "她低声道：“我不会走的。”\n"
            "林深说道：“账本就在柜子里。”\n"
            "林深问道：“你拿到了吗？”"
        )
        profs = style_profile.extract_character_dialogue_profiles([txt])
        self.assertIn("林深", profs)
        for bad in ("他冷冷", "他冷", "她低声", "她低"):
            self.assertNotIn(bad, profs)
        sents, _ = style_profile._sentence_lengths("第一段无标点标题\n第二段正文内容在此")
        self.assertEqual(len(sents), 2)


if __name__ == "__main__":
    unittest.main()
