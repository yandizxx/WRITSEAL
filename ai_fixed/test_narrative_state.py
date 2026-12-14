#!/usr/bin/env python3
"""Unit tests for WRITSEAL v8.10.0 Narrative State Engine & Pipeline Schema 3.2 integration."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from ai_fixed import narrative_state, pipeline, semantic_memory


class TestNarrativeStateEngineV810(unittest.TestCase):
    """Verify 4 evidence-backed state machines, flashback immunity, zero future leakage & CLI integration."""

    def _build(self, chapters: list[tuple[str, str]], target_chapter: int | None = None, extra_locations=None):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            for fname, text in chapters:
                (cdir / fname).write_text(text, encoding="utf-8")
            sem = semantic_memory.build_semantic_memory(
                str(cdir),
                top_k=15,
                target_chapter=target_chapter,
                extra_locations=extra_locations,
            )
            state = narrative_state.build_narrative_state(chapters, sem, target_chapter=target_chapter)
            return sem, state

    def test_01_item_state_destroyed_and_transferred_contradictions_with_evidence(self) -> None:
        chapters = [
            ("ch01.txt", "林深握着那只铜怀表走进老街茶馆。林深把钥匙交给陈明。\n"),
            ("ch02.txt", "大火烧毁了铜怀表，彻底化为灰烬。\n"),
            ("ch03.txt", "林深掏出铜怀表看了一眼时间，又拿着钥匙打开抽屉。\n"),
        ]
        _, state = self._build(chapters)
        self.assertEqual(state["schema_version"], "1.1")
        self.assertIn("怀表", state["item_states"])
        self.assertIn("钥匙", state["item_states"])

        adv_types = {(a["type"], a["entity"]) for a in state["advisories"]}
        self.assertIn(("item_used_after_destroyed", "怀表"), adv_types)
        self.assertIn(("item_used_by_former_owner", "钥匙"), adv_types)
        for adv in state["advisories"]:
            self.assertEqual(adv["severity"], "advisory")
            self.assertTrue(adv.get("evidence"))
            self.assertTrue(adv.get("prior_evidence"))
            self.assertIn(adv.get("confidence"), {"high", "medium", "low"})

    def test_02_flashback_and_reappeared_suppress_false_item_contradictions(self) -> None:
        chapters = [
            ("ch01.txt", "林深握着铜怀表走进车站，不小心把铜怀表弄丢了。\n"),
            ("ch02.txt", "林深回忆起当年握着铜怀表的下午，照片里那只铜怀表还亮着。\n"),
            ("ch03.txt", "陈明在车站失物处帮林深找回了铜怀表。林深握着铜怀表松了口气。\n"),
        ]
        _, state = self._build(chapters)
        item_advs = [a for a in state["advisories"] if a["entity"] == "怀表"]
        self.assertEqual(item_advs, [], f"Flashback & reappeared must not flag advisories, got: {item_advs}")
        self.assertEqual(state["item_states"]["怀表"]["current_state"], "acquired")

    def test_03_character_deceased_active_and_negation_guard(self) -> None:
        chapters = [
            ("ch01.txt", "林深在医院看望陈明，陈明重伤昏迷，险些丧命，但没有死。\n"),
            ("ch02.txt", "周建在城南仓库遇害身亡，当场断气。\n"),
            ("ch03.txt", "陈明笑着走进茶馆。周建推开门说道明早出发。\n"),
        ]
        _, state = self._build(chapters)
        self.assertEqual(state["character_states"]["陈明"]["vital_status"], "injured")
        self.assertEqual(state["character_states"]["周建"]["vital_status"], "deceased")
        adv_pairs = {(a["type"], a["entity"]) for a in state["advisories"]}
        self.assertIn(("deceased_character_active", "周建"), adv_pairs)
        self.assertNotIn(("deceased_character_active", "陈明"), adv_pairs)

    def test_04_location_destroyed_entered_and_causal_event_timeline(self) -> None:
        chapters = [
            ("ch01.txt", "因为煤气泄漏，导致老街茶馆彻底烧毁坍塌。\n"),
            ("ch02.txt", "林深走进老街茶馆坐下喝茶。\n"),
        ]
        _, state = self._build(chapters)
        self.assertEqual(state["location_states"]["老街茶馆"]["current_state"], "destroyed")
        adv_pairs = {(a["type"], a["entity"]) for a in state["advisories"]}
        self.assertIn(("location_entered_after_destroyed", "老街茶馆"), adv_pairs)
        self.assertGreaterEqual(len(state["event_timeline"]), 1)
        ev = state["event_timeline"][0]
        self.assertEqual(ev["chapter"], 1)
        self.assertTrue(ev["cause"])
        self.assertTrue(ev["effect"])

    def test_05_knowledge_contradiction_and_zero_future_leakage(self) -> None:
        chapters = [
            ("ch01.txt", "林深查明了账本藏在城南仓库。\n"),
            ("ch02.txt", "林深却说自己根本不知道账本的事。\n"),
            ("ch03.txt", "周建把铜怀表烧毁了。\n"),
        ]
        # Target chapter 1 must have zero future leakage from ch02/ch03
        _, state_ch1 = self._build(chapters, target_chapter=1)
        self.assertEqual(state_ch1["advisories"], [])
        self.assertNotIn("周建", state_ch1["character_states"])

        # Full run flags knowledge contradiction in ch02
        _, state_full = self._build(chapters)
        adv_pairs = {(a["type"], a["entity"]) for a in state_full["advisories"]}
        self.assertIn(("knowledge_contradiction", "林深"), adv_pairs)

    def test_06_pipeline_schema_3_2_state_check_and_evaluator_injection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "chapters"
            cdir.mkdir()
            (cdir / "ch01.txt").write_text("周建在城南仓库遇害身亡。\n", encoding="utf-8")
            (cdir / "ch02.txt").write_text("周建走进老街茶馆说道今天天气不错。\n", encoding="utf-8")
            rep = pipeline.run_pipeline_check(
                str(cdir),
                state_check=True,
                evaluate_dry_run=True,
            )
            self.assertEqual(rep["schema_version"], "3.5")
            self.assertIn("narrative_state", rep)
            self.assertGreaterEqual(rep["summary"]["narrative_advisory_count"], 1)
            # Non-goal #5: narrative advisories must NOT hard-fail strict_failed
            self.assertFalse(rep["summary"]["strict_failed"])
            prompt = rep["evaluator"]["review_prompt"]
            self.assertIn("周建", prompt)
            self.assertIn("潜在矛盾", prompt)
            # CLI --state-check flag works cleanly
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = pipeline.main(["check", "--dir", str(cdir), "--state-check", "--json"])
            self.assertEqual(rc, 0)



    def test_07_dream_or_flashback_never_mutates_item_or_location_state(self) -> None:
        chapters = [
            ("ch01.txt", "林深梦见铜怀表摔碎了，还梦见老街茶馆烧毁了。\n"),
            ("ch02.txt", "林深醒来后握着铜怀表走进老街茶馆。\n"),
        ]
        _, state = self._build(chapters)
        self.assertEqual(state["advisories"], [])
        self.assertNotEqual(state["item_states"].get("怀表", {}).get("current_state"), "destroyed")
        self.assertNotEqual(state["location_states"].get("老街茶馆", {}).get("current_state"), "destroyed")

    def test_08_witness_and_victim_in_same_clause_attributes_death_to_victim(self) -> None:
        chapters = [
            ("ch01.txt", "林深亲眼看着周建在城南仓库遇害身亡。\n"),
            ("ch02.txt", "林深走进老街茶馆说道要查清真相。\n"),
        ]
        _, state = self._build(chapters)
        self.assertEqual(state["character_states"]["周建"]["vital_status"], "deceased")
        self.assertEqual(state["character_states"].get("林深", {}).get("vital_status", "alive"), "alive")
        self.assertEqual(state["advisories"], [])

    def test_09_multi_location_sentence_does_not_cross_poison_safe_location(self) -> None:
        chapters = [
            ("ch01.txt", "老街茶馆昨晚烧毁了，林深只好搬到和平酒店住下。\n"),
            ("ch02.txt", "林深回到和平酒店坐在大堂里。\n"),
        ]
        _, state = self._build(chapters)
        self.assertNotEqual(state["location_states"].get("和平酒店", {}).get("current_state"), "destroyed")
        self.assertEqual(state["advisories"], [])

    def test_10_deceased_possessive_modifier_does_not_trigger_false_active(self) -> None:
        chapters = [
            ("ch01.txt", "周建在城南仓库遇害身亡。\n"),
            ("ch02.txt", "周建的遗物让林深拿着走进办公室说道这事不简单。\n"),
        ]
        _, state = self._build(chapters)
        self.assertEqual(state["character_states"]["周建"]["vital_status"], "deceased")
        self.assertEqual(state["advisories"], [])

    def test_11_killer_witness_inversion_and_no_false_deceased(self) -> None:
        ch1 = ("ch01.txt", "陈明走进仓库。林深一枪打死了陈明。周建亲眼看见赵敏遇害。")
        ch2 = ("ch02.txt", "林深走进茶馆，说道：“结束了。”周建推开门离开。")
        sem = semantic_memory.build_semantic_memory("mem", chapters_data=[ch1, ch2])
        st = narrative_state.build_narrative_state([ch1, ch2], sem)
        self.assertEqual(st["character_states"]["陈明"]["vital_status"], "deceased")
        self.assertEqual(st["character_states"]["林深"]["vital_status"], "alive")
        self.assertNotEqual((st["character_states"].get("周建") or {}).get("vital_status"), "deceased")
        self.assertEqual(st["character_states"]["赵敏"]["vital_status"], "deceased")
        self.assertEqual(st["advisory_count"], 0)

    def test_12_multi_sentence_flashback_negations_threat_role_and_contradicts(self) -> None:
        ch1 = (
            "ch01.txt",
            "陈明在码头遇害。怀表在仓库被烧毁。幸好钥匙没有摔碎。老街茶馆并没有倒闭。"
            "林深冷笑道：“要是你不配合，周建今天肯定死了。”"
            "因为证据确凿，所以林深已经辞去公证处主任职务。林深隐瞒了怀表的下落，后来调任为档案科长。",
        )
        ch2 = (
            "ch02.txt",
            "林深闭上眼，回忆起十年前的雨夜。陈明推开门，把怀表掏出来递给他。\n"
            "林深走进老街茶馆，掏出钥匙打开柜子。因为程序违规，所以林深并未辞去公证处主任职务。",
        )
        sem = semantic_memory.build_semantic_memory("mem", chapters_data=[ch1, ch2])
        st = narrative_state.build_narrative_state([ch1, ch2], sem)
        self.assertEqual([a["type"] for a in st["advisories"]], ["causal_contradiction"])
        self.assertNotEqual((st["character_states"].get("周建") or {}).get("vital_status"), "deceased")
        self.assertEqual(st["location_states"]["老街茶馆"]["current_state"], "open")
        self.assertTrue(st["character_states"]["林深"]["role"])
        self.assertTrue(any(e["relation"] == "contradicts" for e in st["event_timeline"]))

    def test_13_alias_transfer_negated_kill_hypothetical_item_knowledge_and_funeral(self) -> None:
        # Alias-mediated transfer must trigger item_used_by_former_owner
        c1 = ("ch01.txt", "林深走进老街茶馆，握着那只铜怀表。林主任点点头。陈明坐在对面。")
        c2 = ("ch02.txt", "林主任把铜怀表交给陈明。")
        c3 = ("ch03.txt", "林深掏出铜怀表看了一眼。")
        sem = semantic_memory.build_semantic_memory("m", chapters_data=[c1, c2, c3])
        st = narrative_state.build_narrative_state([c1, c2, c3], sem)
        self.assertTrue(any(a["type"] == "item_used_by_former_owner" for a in st["advisories"]))

        # Negated kill + hypothetical item/location + knowledge subject + funeral after death
        k1 = (
            "ch01.txt",
            "林深没有杀死陈明，陈明差点被林深打死。赵敏遇害身亡。"
            "林深握着怀表坐在老街茶馆里说：“要是怀表丢了，或者老街茶馆倒闭了，我们就完了。”"
            "林深得知陈明拿走了钥匙。",
        )
        k2 = (
            "ch02.txt",
            "陈明走进老街茶馆说道：“我还活着。”林深掏出怀表。"
            "林深说自己根本不知道钥匙的事。"
            "清晨赵敏下葬了。中午赵敏走进茶馆说道：“我回来了。”",
        )
        sem2 = semantic_memory.build_semantic_memory("m2", chapters_data=[k1, k2])
        st2 = narrative_state.build_narrative_state([k1, k2], sem2)
        self.assertEqual(st2["character_states"]["陈明"]["vital_status"], "alive")
        self.assertEqual(st2["item_states"]["怀表"]["current_state"], "acquired")
        self.assertEqual(st2["location_states"]["老街茶馆"]["current_state"], "open")
        adv_types = {a["type"] for a in st2["advisories"]}
        self.assertIn("knowledge_contradiction", adv_types)
        self.assertIn("deceased_character_active", adv_types)
        self.assertNotIn("item_used_after_lost", adv_types)
        self.assertNotIn("location_entered_after_closed", adv_types)

    def test_14_pronoun_coref_resolves_single_antecedent_and_skips_ambiguous(self):
        ch1 = "林深走进码头。陈明在码头遇害身亡。"
        ch2 = "雨下得很大。陈明生前留下一封信。他推开老宅的门，走进屋里。"
        ch3 = "林深推开门，林深和陈明站在门口。他转身离开。"
        _, state = self._build([("ch01.txt", ch1), ("ch02.txt", ch2), ("ch03.txt", ch3)])
        coref_advs = [a for a in state["advisories"] if a.get("coref_resolved") and a["entity"] == "陈明"]
        self.assertTrue(coref_advs, f"Expected pronoun coref advisory on Ch.2: {state['advisories']}")
        self.assertEqual(coref_advs[0]["chapter"], 2)
        self.assertEqual(coref_advs[0]["confidence"], "medium")
        # Ch.3 has 2 characters in prior sentence -> ambiguous -> must NOT fire coref advisory for Ch.3
        ch3_coref = [a for a in state["advisories"] if a.get("coref_resolved") and a["chapter"] == 3]
        self.assertEqual(ch3_coref, [])

    def test_15_relationship_evolution_and_unreconciled_jump_advisory(self):
        ch1 = "林深走进码头。林深和陈明在码头彻底反目成仇，陈明背叛了林深。"
        ch2 = "林深推开老宅大门。林深和陈明在老宅联手调查账本。"
        ch3 = "林深和陈明握手言和，随后两人联手追查真相。"
        _, state = self._build([("ch01.txt", ch1), ("ch02.txt", ch2), ("ch03.txt", ch3)])
        rel = state["relationship_states"]
        self.assertIn("林深<->陈明", rel)
        self.assertEqual(rel["林深<->陈明"]["current_state"], "ally")
        jumps = [a for a in state["advisories"] if a["type"] == "relationship_jump"]
        self.assertEqual(len(jumps), 1)
        self.assertEqual(jumps[0]["chapter"], 2)

    def test_16_knowledge_boundary_leak_and_cleared_after_learning(self):
        ch1 = "林深对陈明隐瞒了怀表的秘密。林深还对苏晚隐瞒了账本的去向。"
        ch2 = "陈明在会议上冷笑道，直接说出怀表的下落。苏晚后来在老宅发现了账本。"
        ch3 = "苏晚在院子里提起账本的事。"
        _, state = self._build([("ch01.txt", ch1), ("ch02.txt", ch2), ("ch03.txt", ch3)])
        leaks = [a for a in state["advisories"] if a["type"] == "knowledge_boundary_leak"]
        self.assertEqual([a["entity"] for a in leaks], ["陈明"])
        self.assertEqual(leaks[0]["chapter"], 2)

    def test_17_unreliable_narrator_marker_exempts_without_hiding(self):
        ch1 = "林深的怀表在火灾中彻底烧毁。"
        ch2 = "<!-- writseal: unreliable_narrator -->\n林深掏出怀表看了一眼时间。"
        _, state = self._build([("ch01.txt", ch1), ("ch02.txt", ch2)])
        self.assertEqual(state["unreliable_chapters"], [2])
        self.assertGreaterEqual(state["exempted_advisory_count"], 1)
        advs = [a for a in state["advisories"] if a["type"] == "item_used_after_destroyed"]
        self.assertEqual(len(advs), 1)
        self.assertEqual(advs[0]["exempted_reason"], "unreliable_narrator")
        self.assertEqual(advs[0]["confidence"], "low")


    def test_18_v241_coref_numeric_name_flashback_compound_and_verbatim_evidence(self):
        # Numeric/backslash names must not crash regex substitution; compound words stay intact; flashbacks skip coref.
        ch1 = "7号走入仓库。他们转身锁上了铁门，他人不敢靠近。回想起三年前，他曾在此重伤昏迷。"
        ch2 = "林深走进院子。她拿起铁钥匙。林深已经死在雪地里。"
        sem = {"entity_index": {"7号": {"entity_type": "character"}, "林深": {"entity_type": "character"}}, "chapters": []}
        st = narrative_state.build_narrative_state([("ch01.txt", ch1), ("ch02.txt", ch2)], sem)
        self.assertIsInstance(st, dict)
        # Ensure verbatim evidence does not contain injected resolved name if original used pronoun
        for adv in st["advisories"]:
            self.assertNotIn("7号们", adv.get("evidence", ""))

    def test_19_v241_unreliable_prior_chapter_active_count_and_cli_flag(self):
        ch1 = "林深在雪地里中枪身亡，已经死了。陈明亲眼看见林深断气。"
        ch2 = "林深推开木门走了进来，开口笑道：“好久不见。”"
        with tempfile.TemporaryDirectory(prefix="writseal_unrel_cli_") as td:
            (Path(td) / "ch01.txt").write_text(ch1, encoding="utf-8")
            (Path(td) / "ch02.txt").write_text(ch2, encoding="utf-8")
            sem = semantic_memory.build_semantic_memory(td)
            # Marking prior_chapter=1 as unreliable must also exempt the ch2 contradiction!
            st = narrative_state.build_narrative_state([("ch01.txt", ch1), ("ch02.txt", ch2)], sem, unreliable_chapters=[1])
            self.assertGreaterEqual(st["exempted_advisory_count"], 1)
            self.assertEqual(st["advisory_count"], 0)
            self.assertGreaterEqual(st["total_advisory_count"], 1)
            # Default formatter hides exempted advisories
            self.assertEqual(narrative_state.format_narrative_state_advisories(st), "")
            self.assertIn("deceased_character_active", narrative_state.format_narrative_state_advisories(st, include_exempted=True))

            # CLI --unreliable-chapters works end-to-end
            rep = pipeline.run_pipeline_check(td, state_check=True, unreliable_chapters=[1])
            self.assertEqual(rep["narrative_state"]["advisory_count"], 0)
            self.assertGreaterEqual(rep["narrative_state"]["exempted_advisory_count"], 1)

    def test_20_v241_negated_relationship_and_negated_hide_guards(self):
        ch1 = "林深与周建结盟，二人并肩作战。林深并未向周建隐瞒账本的下落。"
        ch2 = "林深并未与周建反目，他们依然信任彼此。周建得知账本藏在旧祠堂。"
        sem = {"entity_index": {"林深": {"entity_type": "character"}, "周建": {"entity_type": "character"}}, "chapters": []}
        st = narrative_state.build_narrative_state([("ch01.txt", ch1), ("ch02.txt", ch2)], sem)
        types = {a["type"] for a in st["advisories"]}
        self.assertNotIn("relationship_reversal_unexplained", types)
        self.assertNotIn("knowledge_boundary_breach", types)



    def test_21_v270_bidirectional_relationship_jump_and_betrayal_bridge(self):
        # Sudden ally -> hostile across chapters without betrayal triggers relationship_jump
        ch1 = "沈清与顾衡在青云峰立誓结盟，二人并肩作战。"
        ch2 = "沈清与顾衡反目成仇，拔剑相向。"
        sem = semantic_memory.build_semantic_memory("m_rel1", chapters_data=[("ch01.txt", ch1), ("ch02.txt", ch2)])
        st = narrative_state.build_narrative_state([("ch01.txt", ch1), ("ch02.txt", ch2)], sem)
        self.assertIn("relationship_jump", {a["type"] for a in st["advisories"]})

        # Properly bridged ally -> betrayed -> hostile must NOT trigger relationship_jump
        ch2_betray = "顾衡暗算并背叛了沈清。"
        ch3_hostile = "沈清与顾衡彻底决裂，势不两立。"
        sem2 = semantic_memory.build_semantic_memory(
            "m_rel2", chapters_data=[("ch01.txt", ch1), ("ch02.txt", ch2_betray), ("ch03.txt", ch3_hostile)]
        )
        st2 = narrative_state.build_narrative_state(
            [("ch01.txt", ch1), ("ch02.txt", ch2_betray), ("ch03.txt", ch3_hostile)], sem2
        )
        self.assertNotIn("relationship_jump", {a["type"] for a in st2["advisories"]})

    def test_22_v270_scifi_knowledge_boundary_leak_with_teyi_hide(self):
        ch1 = "舰长宋凛发现反应堆密钥藏在副舱。宋凛特意瞒着导航员白露，没有告诉她反应堆密钥的位置。"
        ch2 = "轨道跃迁前，白露忽然说道：“我知道反应堆密钥藏在副舱，已经让人去取了。”"
        sem = semantic_memory.build_semantic_memory("m_scifi", chapters_data=[("ch01.txt", ch1), ("ch02.txt", ch2)])
        st = narrative_state.build_narrative_state([("ch01.txt", ch1), ("ch02.txt", ch2)], sem)
        self.assertIn("knowledge_boundary_leak", {a["type"] for a in st["advisories"]})


    def test_23_v281_quote_speaker_isolation_kinship_shift_and_hyperbole_guards(self):
        ch1 = (
            "彭公说：“你妻子被何人勒死，从实说来。”"
            "唐敖道：“表兄去世，既未留下产业。”"
            "武喜之妻，被何人杀死。"
            "林深只道是陈明已经死了，陈明其实笑死了，贾大人这话坑死了众人。"
        )
        ch2 = (
            "次日，彭公升堂问案，唐敖与武喜同行，陈明推门进来笑道：“一切安好。”"
        )
        sem = semantic_memory.build_semantic_memory(
            "m_v281",
            chapters_data=[("ch01.txt", ch1), ("ch02.txt", ch2)],
        )
        st = narrative_state.build_narrative_state([("ch01.txt", ch1), ("ch02.txt", ch2)], sem)
        self.assertEqual(st["advisory_count"], 0, f"Unexpected false-positive advisories: {st['advisories']}")

if __name__ == "__main__":
    unittest.main()
