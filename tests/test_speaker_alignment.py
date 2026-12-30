"""Synthetic PCM/word/speaker intervals only; no media, model or identities."""
from dataclasses import replace
import random
import unittest

from backend.speaker_alignment import (
    AlignmentError, SegmentClock, SpeakerSpan, Token, align_speakers,
)

RATE = 16000


def sm(ms):
    return ms * RATE // 1000


def segment(sid="seg1", epoch="epoch1", start=0, duration=10000, active=0,
            observed=1000, observed_end=None, anchor=None):
    return SegmentClock(sid, epoch, sm(start), sm(start + duration), active, duration,
                        observed, observed + duration if observed_end is None else observed_end, anchor)


def tok(i, text, start, end, word_start=True):
    return Token(i, text, None if start is None else sm(start), None if end is None else sm(end), word_start)


def spk(label, start, end):
    return SpeakerSpan(label, sm(start), sm(end))


class AlignmentTests(unittest.TestCase):
    def align(self, tokens, speakers=(), segments=None, **kwargs):
        return align_speakers(segments=(segment(),) if segments is None else segments,
                              tokens=tokens, speaker_spans=speakers, **kwargs)

    def denied(self, code, fn):
        with self.assertRaises(AlignmentError) as error:
            fn()
        self.assertEqual(error.exception.code, code)

    def test_interior_exact_sample_overlap_is_heuristic(self):
        g = self.align((tok(1, "hello", 1000, 1300),), (spk("speaker_0", 0, 5000),)).groups[0]
        self.assertEqual((g.speaker, g.candidate, g.dominant_coverage_permille, g.attribution),
                         ("speaker_0", "speaker_0", 1000, "heuristic"))
        self.assertEqual((g.start_sample, g.end_sample), (sm(1000), sm(1300)))
        self.assertEqual((g.start_anchor.active_ms, g.start_anchor.epoch_ms), (1000, None))
        self.assertEqual((g.mapped_intervals[0].active_start_ms, g.mapped_intervals[0].active_end_ms),
                         (1000, 1300))

    def test_exact_seventy_percent_gap_is_candidate_not_speaker(self):
        g = self.align((tok(1, "word", 1000, 2000),), (spk("speaker_0", 800, 1700),)).groups[0]
        self.assertIsNone(g.speaker)
        self.assertEqual((g.candidate, g.dominant_coverage_permille), ("speaker_0", 700))
        self.assertIn("silence_or_uncovered", g.reasons)
        g = self.align((tok(1, "word", 1000, 2000),), (spk("speaker_0", 800, 1699),)).groups[0]
        self.assertIsNone(g.candidate)
        self.assertIn("insufficient_coverage", g.reasons)

    def test_fast_turn_never_carries_previous_speaker(self):
        tokens = (tok(1, "before", 500, 800), tok(2, "switch", 1000, 1500),
                  tok(3, "after", 2000, 2300))
        out = self.align(tokens, (spk("speaker_0", 0, 1400), spk("speaker_1", 1400, 3500))).groups
        self.assertEqual(out[0].speaker, "speaker_0")
        self.assertIsNone(out[1].speaker)
        self.assertEqual((out[1].candidate, out[1].dominant_coverage_permille), ("speaker_0", 800))
        self.assertIn("speaker_turn", out[1].reasons)
        self.assertEqual(out[2].speaker, "speaker_1")

    def test_two_simultaneous_speakers_always_unknown(self):
        g = self.align((tok(1, "overlap", 1000, 2000),),
                       (spk("speaker_0", 0, 3000), spk("speaker_1", 1950, 2050))).groups[0]
        self.assertEqual(g.dominant_coverage_permille, 950)
        self.assertIsNone(g.speaker)
        self.assertIsNone(g.candidate)
        self.assertIn("simultaneous_speakers", g.reasons)

    def test_half_open_edge_no_false_overlapping(self):
        g = self.align((tok(1, "edge", 1000, 1500),),
                       (spk("speaker_0", 0, 1500), spk("speaker_1", 1500, 4000))).groups[0]
        self.assertIsNone(g.speaker)
        self.assertEqual(g.candidate, "speaker_0")
        self.assertIn("boundary_collar", g.reasons)
        self.assertNotIn("simultaneous_speakers", g.reasons)

    def test_collar_uses_exact_sample_distance(self):
        a = self.align((tok(1, "close", 199, 400), tok(2, "inside", 1200, 1800)),
                       (spk("speaker_0", 0, 2000),)).groups
        self.assertIn("boundary_collar", a[0].reasons)
        self.assertIsNone(a[0].speaker)
        self.assertEqual(a[1].speaker, "speaker_0")
        self.denied("invalid_alignment_config", lambda: self.align((), collar_ms=100))

    def test_silence_gap_never_carries_last_label(self):
        a = self.align((tok(1, "known", 500, 800), tok(2, "gap", 2000, 2200)),
                       (spk("speaker_0", 0, 1000),)).groups
        self.assertEqual(a[0].speaker, "speaker_0")
        self.assertIsNone(a[1].speaker)
        self.assertIsNone(a[1].candidate)
        self.assertIn("silence_or_uncovered", a[1].reasons)

    def test_same_speaker_duplicate_and_overlap_are_idempotent(self):
        t = (tok(1, "middle", 1350, 1650),)
        a = self.align(t, (spk("speaker_0", 0, 3500),))
        b = self.align(t, (spk("speaker_0", 0, 1800), spk("speaker_0", 0, 1800),
                           spk("speaker_0", 1300, 3500)))
        self.assertEqual(a, b)

    def test_no_duration_does_not_invent_end(self):
        a = self.align((tok(1, "first", 1000, None), tok(2, "second", 1500, 2000)),
                       (spk("speaker_0", 0, 3500),)).groups
        self.assertEqual(a[0].start_sample, sm(1000))
        self.assertIsNone(a[0].end_sample)
        self.assertEqual(a[0].mapped_intervals, ())
        self.assertIsNone(a[0].speaker)
        self.assertIn("duration_unknown", a[0].reasons)
        self.assertEqual(a[1].speaker, "speaker_0")

    def test_missing_start_never_interpolates(self):
        g = self.align((tok(1, "word", None, 1200),), (spk("speaker_0", 0, 5000),)).groups[0]
        self.assertIsNone(g.start_sample)
        self.assertIsNone(g.start_anchor)
        self.assertEqual(g.end_sample, sm(1200))
        self.assertIsNone(g.speaker)

    def test_clamped_time_unknown_and_does_not_poison_next_word(self):
        a = self.align((tok(1, "bad", -100, 500), tok(2, "next", 1000, 1400)),
                       (spk("speaker_0", 0, 5000),)).groups
        self.assertEqual(a[0].start_sample, 0)
        self.assertIn("clamped_time", a[0].reasons)
        self.assertIsNone(a[0].speaker)
        self.assertEqual(a[1].speaker, "speaker_0")

    def test_malformed_and_nonpositive_timing_retains_text(self):
        tokens = (Token(1, "boolean", True, sm(1200), True),
                  tok(2, "negative", -300, 1500), tok(3, "reversed", 2000, 1900),
                  tok(4, "zero", 2500, 2500), tok(5, "good", 3000, 3300))
        a = self.align(tokens, (spk("speaker_0", 0, 5000),)).groups
        self.assertEqual("".join(x.text for x in a), "".join(t.text for t in tokens))
        self.assertTrue(all(x.speaker is None for x in a[:4]))
        self.assertIn("malformed_time", a[0].reasons)
        self.assertIn("nonpositive_time", a[2].reasons)
        self.assertIsNone(a[3].end_sample)
        self.assertEqual(a[4].speaker, "speaker_0")

    def test_out_of_order_token_time_marks_unknown(self):
        a = self.align((tok(1, "one", 1500, 1800), tok(2, "two", 1000, 1600)),
                       (spk("speaker_0", 0, 5000),)).groups
        self.assertIn("nonmonotonic_time", a[1].reasons)
        self.assertIsNone(a[1].speaker)

    def test_overlapping_word_time_downgrades_both(self):
        a = self.align((tok(1, "one", 1000, 1800), tok(2, "two", 1700, 2000)),
                       (spk("speaker_0", 0, 5000),)).groups
        self.assertTrue(all(x.speaker is None for x in a))
        self.assertTrue(all("overlapping_group_time" in x.reasons for x in a))

    def test_break_pcm_segment_mapping_never_invents_break_audio(self):
        segments = (segment("a", "e", 0, 2000, 0, 1000, anchor=1000),
                    segment("b", "e", 2000, 2000, 2000, 6000, anchor=6000))
        a = self.align((tok(1, "one", 1000, 1300), tok(2, "cross", 1900, 2200),
                        tok(3, "two", 2500, 2800)), (spk("speaker_0", 0, 4000),), segments).groups
        self.assertEqual(a[0].start_anchor.epoch_ms, 2000)
        self.assertEqual(a[2].start_anchor.epoch_ms, 6500)
        self.assertEqual(a[2].start_anchor.active_ms, 2500)
        self.assertEqual(len(a[1].mapped_intervals), 2)
        self.assertEqual((a[1].mapped_intervals[0].epoch_end_ms, a[1].mapped_intervals[1].epoch_start_ms),
                         (3000, 6000))
        self.assertIsNone(a[1].speaker)
        self.assertIn("segment_boundary", a[1].reasons)

    def test_adjacent_pcm_segment_collar_even_when_same_speaker_spans_break(self):
        segments = (segment("a", "e", 0, 2000, 0, 1000),
                    segment("b", "e", 2000, 2000, 2000, 6000))
        out = self.align((tok(1, "near stop", 1650, 1900), tok(2, "near resume", 2050, 2400)),
                         (spk("speaker_0", 0, 4000),), segments).groups
        self.assertTrue(all(g.speaker is None and g.candidate=="speaker_0" for g in out))
        self.assertTrue(all("segment_boundary_collar" in g.reasons for g in out))

    def test_new_epoch_and_unverified_anchor_have_no_absolute_clock(self):
        segments = (segment("a", "old", 0, 2000, 0, 800000),
                    segment("b", "new", 2000, 2000, 5000, 100))
        a = self.align((tok(1, "new epoch", 2400, 2700),),
                       (spk("speaker_0", 0, 4000),), segments).groups[0]
        self.assertEqual((a.start_anchor.clock_epoch, a.start_anchor.active_ms), ("new", 5400))
        self.assertIsNone(a.start_anchor.epoch_ms)
        self.assertIsNone(a.mapped_intervals[0].epoch_end_ms)
        self.assertIn("word_boundary_approximate", a.reasons)

    def test_sample_at_exact_segment_boundary_maps_to_following_segment(self):
        segments = (segment("a", "e", 0, 2000, 0, 1000),
                    segment("b", "e", 2000, 2000, 2000, 6000))
        a = self.align((tok(1, "start", 2000, None),), (), segments).groups[0]
        self.assertEqual(a.start_anchor.segment_id, "b")
        self.assertEqual(a.start_anchor.segment_sample, 0)

    def test_segment_overlap_duration_and_anchor_validation(self):
        self.denied("pcm_duration_mismatch", lambda: self.align((), segments=(
            replace(segment(), pcm_end_sample=sm(9000)),)))
        self.denied("clock_anchor_invalid", lambda: self.align((), segments=(
            segment(anchor=1500),)))
        self.denied("capture_clock_order", lambda: self.align((), segments=(
            segment("a", "e", 0, 2000, 0, 1000), segment("b", "e", 2000, 2000, 2000, 1500))))
        self.denied("pcm_segment_order", lambda: self.align((), segments=(
            segment("a", "e", 0, 2000, 0, 1000), segment("b", "e", 2001, 2000, 2000, 6000))))
        self.denied("duplicate_segment", lambda: self.align((), segments=(
            segment("a", "e", 0, 2000, 0, 1000), segment("a", "e", 2000, 2000, 2000, 6000))))

    def test_multilingual_bpe_and_rtl_text_preservation(self):
        t = (tok(1, "שָׁ", 1000, 1100, True), tok(2, "לוֹם", 1100, 1250, False),
             tok(3, " API", 1400, 1650, True), tok(4, "־", 1650, 1700, False),
             tok(5, "בדיקה", 1700, 2000, False))
        a = self.align(t, (spk("speaker_0", 0, 5000),)).groups
        self.assertEqual([x.text for x in a], ["שָׁלוֹם", " API־בדיקה"])
        self.assertEqual([x.token_ids for x in a], [(1, 2), (3, 4, 5)])
        self.assertEqual([x.speaker for x in a], ["speaker_0", "speaker_0"])
        self.assertEqual("".join(x.text for x in a), "".join(x.text for x in t))

    def test_fallback_boundary_and_multiword_piece_are_approximate(self):
        a = self.align((tok(1, "bonjour", 1000, 1250, None),
                        tok(2, " שלום עולם", 1500, 2000, None)),
                       (spk("speaker_0", 0, 5000),)).groups
        self.assertEqual(len(a), 2)
        self.assertEqual(a[1].text, " שלום עולם")
        self.assertIn("word_boundary_approximate", a[1].reasons)
        self.assertEqual(a[1].attribution, "heuristic")

    def test_explicit_boundary_conflict_unknown(self):
        a = self.align((tok(1, "hello", 1000, 1300, True), tok(2, " world", 1500, 1750, False)),
                       (spk("speaker_0", 0, 5000),)).groups[0]
        self.assertIn("word_boundary_conflict", a.reasons)
        self.assertIsNone(a.speaker)

    def test_malformed_label_span_order_and_token_duplicate(self):
        self.denied("invalid_speaker_span", lambda: self.align((), (spk("Real Name", 0, 1000),)))
        self.denied("speaker_span_order", lambda: self.align((), (spk("speaker_1", 100, 200), spk("speaker_0", 0, 100))))
        self.denied("invalid_speaker_span", lambda: self.align((), (spk("speaker_1", 100, 100),)))
        self.denied("token_order_or_duplicate", lambda: self.align((tok(1, "one", 1000, 1200), tok(1, "two", 1300, 1500))))
        self.denied("invalid_token_text", lambda: self.align((Token(1, chr(0xD800)),)))

    def test_seeded_interval_coverage_matches_point_oracle(self):
        # Independent small brute-force sample-column oracle; boundaries
        # aligned to ms so integer coverage is exact at 16 kHz.
        rng = random.Random(107)
        for _ in range(120):
            lo=rng.randrange(250, 1600);hi=min(1950,lo+rng.randrange(1,450))
            intervals=[]
            for _ in range(rng.randrange(0,10)):
                start=rng.randrange(0,1900)
                end=rng.randrange(start+1,2001)
                intervals.append((f"speaker_{rng.randrange(3)}",start,end))
            intervals.sort(key=lambda x:x[1])
            g=self.align((tok(1," word",lo,hi),),
                         tuple(spk(*x) for x in intervals),
                         (segment(duration=2000),)).groups[0]
            counts={};has_overlap=False;has_gap=False
            for point in range(lo,hi):
                active={label for label,start,end in intervals if start<=point<end}
                if len(active)==0:has_gap=True
                elif len(active)>1:has_overlap=True
                else:
                    label=next(iter(active));counts[label]=counts.get(label,0)+1
            best=max(counts.values(),default=0)
            expected_ratio=best*1000//(hi-lo)
            winners=[label for label,n in counts.items() if n==best]
            expected_candidate=(winners[0] if len(winners)==1 and expected_ratio>=700 and not has_overlap else None)
            self.assertEqual(g.dominant_coverage_permille,expected_ratio)
            self.assertEqual(g.candidate,expected_candidate)
            if has_overlap or has_gap or len(counts)>1:
                self.assertIsNone(g.speaker)
            if g.speaker is not None:
                self.assertEqual(counts,{g.speaker:hi-lo})

    def test_empty_inputs_return_no_groups(self):
        self.assertEqual(self.align(()).groups, ())

    def test_mapping_span_limit_does_not_return_truncated_ranges(self):
        segments = tuple(segment(f"s{i}", "e", i*100, 100, i*100, i*200) for i in range(25))
        g = self.align((tok(1, "bad long interval", 1, 2499),),
                       (spk("speaker_0", 0, 2500),), segments).groups[0]
        self.assertIn("mapping_limit", g.reasons)
        self.assertEqual(g.mapped_intervals, ())
        self.assertIsNone(g.speaker)

    def test_cancellation_is_all_or_nothing(self):
        calls = [0]
        def cancelled():
            calls[0] += 1
            return calls[0] >= 10
        self.denied("alignment_cancelled", lambda: self.align(
            tuple(tok(i, " one", i*400 + 50, i*400 + 100) for i in range(20)),
            (spk("speaker_0", 0, 10000),), cancelled=cancelled))
        self.assertGreaterEqual(calls[0], 10)
        self.denied("alignment_cancelled", lambda: self.align((), cancelled=lambda: None))

    def test_45_minute_synthetic_word_span_workload(self):
        segments = tuple(segment(f"seg{i}", "e", i*60000, 60000, i*60000, i*61000)
                         for i in range(45))
        tokens = tuple(tok(i, " word", i*1000+300, i*1000+600) for i in range(2700))
        speakers = tuple(spk(f"speaker_{i%3}", i*10000, (i+1)*10000) for i in range(270))
        out = self.align(tokens, speakers, segments)
        self.assertEqual(len(out.groups), 2700)
        self.assertEqual(out.groups[-1].start_sample, sm(2699300))
        self.assertTrue(all(g.speaker is not None and len(g.mapped_intervals)==1 for g in out.groups))
        self.assertEqual(out, self.align(tokens, speakers, segments))

    def test_realistic_150_words_per_minute_and_boundary_uncertainty(self):
        segments = tuple(segment(f"seg{i}", "e", i*60000, 60000, i*60000, i*61000)
                         for i in range(45))
        tokens = tuple(tok(i, " word", i*400+250, i*400+350) for i in range(6750))
        speakers = tuple(spk(f"speaker_{i%3}", i*10000, (i+1)*10000) for i in range(270))
        out = self.align(tokens, speakers, segments)
        self.assertEqual(len(out.groups), 6750)
        self.assertEqual(sum(g.attribution=="unknown" for g in out.groups), 270)
        self.assertTrue(all(g.candidate is not None for g in out.groups))


if __name__ == "__main__":
    unittest.main()
