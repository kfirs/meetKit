"""Local, deterministic anonymous-speaker alignment reference.

No audio/model calls, media access, identity inference, persistence, or delivery.
All sample offsets are synthetic/trusted adapter input on one concatenated PCM
stream; all intervals are half-open. "Speaker" is a meeting-local label, not an
identified person. A score is coverage, never statistical confidence.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, replace
import re
from typing import Callable

ALGORITHM = "sample-interval-overlap-v1"
MAX_SEGMENTS = 2048
MAX_TOKENS = 100_000
MAX_SPANS = 50_000
MAX_TEXT_CHARS = 2_000_000
MAX_PIECE_CHARS = 1024
MAX_GROUP_TOKENS = 256
MAX_GROUP_CHARS = 4096
MAX_MEDIA_MS = 86_400_000
MAX_CLOCK_MS = 2**53 - 1
MAX_GROUP_MS = 30_000
MAX_GROUP_SEGMENTS = 16
MIN_COVERAGE_PERMILLE = 700
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
SPEAKER_RE = re.compile(r"speaker_[0-9]{1,4}\Z")


class AlignmentError(ValueError):
    """Safe error code; no transcript, speaker identifier or timestamps in errors."""
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def fail(code):
    raise AlignmentError(code)


@dataclass(frozen=True, slots=True)
class SegmentClock:
    segment_id: str
    clock_epoch: str
    pcm_start_sample: int
    pcm_end_sample: int
    active_start_ms: int
    duration_ms: int
    observed_start_ms: int
    observed_end_ms: int
    # Optional verified external PCM origin, *not* inferred from segment-open.
    pcm_epoch_anchor_ms: int | None = None


@dataclass(frozen=True, slots=True)
class Token:
    token_id: int
    text: str
    start_sample: int | None = None
    end_sample: int | None = None
    word_start: bool | None = None


@dataclass(frozen=True, slots=True)
class SpeakerSpan:
    label: str
    start_sample: int
    end_sample: int


@dataclass(frozen=True, slots=True)
class MappedPoint:
    segment_id: str
    clock_epoch: str
    pcm_sample: int
    segment_sample: int
    active_ms: int
    epoch_ms: int | None


@dataclass(frozen=True, slots=True)
class MappedInterval:
    segment_id: str
    clock_epoch: str
    pcm_start_sample: int
    pcm_end_sample: int
    segment_start_sample: int
    segment_end_sample: int
    active_start_ms: int
    active_end_ms: int
    epoch_start_ms: int | None
    epoch_end_ms: int | None


@dataclass(frozen=True, slots=True)
class Group:
    text: str
    token_ids: tuple[int, ...]
    start_sample: int | None
    end_sample: int | None
    start_anchor: MappedPoint | None
    mapped_intervals: tuple[MappedInterval, ...]
    # Only assigned for uncontested, full-coverage interior intervals.
    speaker: str | None
    # Optional non-authoritative dominant candidate for user review.
    candidate: str | None
    dominant_coverage_permille: int | None
    attribution: str  # "unknown" or "heuristic"
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Alignment:
    algorithm: str
    sample_rate: int
    collar_ms: int
    groups: tuple[Group, ...]


@dataclass(frozen=True, slots=True)
class _Time:
    start: int | None
    end: int | None
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Region:
    start: int
    end: int
    kind: str
    label: str | None


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _id(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


def _tuple(value, maximum, code):
    if type(value) is not tuple or len(value) > maximum:
        fail(code)


def _cancel(check):
    if check is not None:
        if not callable(check):
            fail("invalid_cancellation")
        # A cancellation callback exception is not treated as permission to run.
        try:
            stopped = check()
        except Exception:
            fail("alignment_cancelled")
        if stopped is not False:
            fail("alignment_cancelled")


def _validate_segments(segments, rate, check):
    _tuple(segments, MAX_SEGMENTS, "invalid_segments")
    if not segments:
        fail("segments_required")
    max_samples = rate * MAX_MEDIA_MS // 1000
    expected_pcm = 0
    prior_active_end = 0
    epoch_ends = {}
    seen = set()
    for i, s in enumerate(segments):
        if i % 128 == 0:
            _cancel(check)
        if not isinstance(s, SegmentClock) or not _id(s.segment_id) or not _id(s.clock_epoch):
            fail("invalid_segment")
        if s.segment_id in seen:
            fail("duplicate_segment")
        seen.add(s.segment_id)
        if (not _integer(s.pcm_start_sample, 0, max_samples) or
                not _integer(s.pcm_end_sample, 1, max_samples) or
                s.pcm_start_sample != expected_pcm or s.pcm_end_sample <= s.pcm_start_sample):
            fail("pcm_segment_order")
        if (not _integer(s.active_start_ms, 0, MAX_MEDIA_MS) or
                not _integer(s.duration_ms, 1, MAX_MEDIA_MS) or
                s.active_start_ms < prior_active_end or
                s.active_start_ms + s.duration_ms > MAX_MEDIA_MS):
            fail("active_segment_order")
        # PCM length must agree with canonical recorded duration to one ms
        # (the quantization already present in journal media descriptors).
        if abs((s.pcm_end_sample - s.pcm_start_sample) * 1000 -
               s.duration_ms * rate) > rate:
            fail("pcm_duration_mismatch")
        if (not _integer(s.observed_start_ms, 0, MAX_CLOCK_MS) or
                not _integer(s.observed_end_ms, 0, MAX_CLOCK_MS) or
                s.observed_end_ms - s.observed_start_ms < s.duration_ms or
                s.observed_start_ms < epoch_ends.get(s.clock_epoch, 0)):
            fail("capture_clock_order")
        if s.pcm_epoch_anchor_ms is not None and (
                not _integer(s.pcm_epoch_anchor_ms, s.observed_start_ms, s.observed_end_ms) or
                s.pcm_epoch_anchor_ms + s.duration_ms > s.observed_end_ms):
            fail("clock_anchor_invalid")
        epoch_ends[s.clock_epoch] = s.observed_end_ms
        prior_active_end = s.active_start_ms + s.duration_ms
        expected_pcm = s.pcm_end_sample
    return expected_pcm, tuple(s.pcm_start_sample for s in segments)


def _validate_tokens(tokens, check):
    _tuple(tokens, MAX_TOKENS, "invalid_tokens")
    last_id = -1
    total_chars = 0
    for i, token in enumerate(tokens):
        if i % 128 == 0:
            _cancel(check)
        if not isinstance(token, Token) or not _integer(token.token_id, 0, MAX_CLOCK_MS):
            fail("invalid_token")
        if token.token_id <= last_id:
            fail("token_order_or_duplicate")
        last_id = token.token_id
        if not isinstance(token.text, str) or not 1 <= len(token.text) <= MAX_PIECE_CHARS:
            fail("invalid_token_text")
        try:
            token.text.encode("utf-8", errors="strict")
        except UnicodeError:
            fail("invalid_token_text")
        total_chars += len(token.text)
        if total_chars > MAX_TEXT_CHARS:
            fail("text_limit")
        if token.word_start is not None and type(token.word_start) is not bool:
            fail("invalid_word_boundary")


def _regions(spans, total, check):
    _tuple(spans, MAX_SPANS, "invalid_speaker_spans")
    events = []
    last_start = -1
    # Duplicate interval observations from one anonymous speaker are
    # idempotent, not independent competing speakers.
    seen = set()
    for i, span in enumerate(spans):
        if i % 128 == 0:
            _cancel(check)
        if (not isinstance(span, SpeakerSpan) or not isinstance(span.label, str) or
                SPEAKER_RE.fullmatch(span.label) is None or
                not _integer(span.start_sample, 0, total) or
                not _integer(span.end_sample, 0, total) or
                span.start_sample >= span.end_sample):
            fail("invalid_speaker_span")
        if span.start_sample < last_start:
            fail("speaker_span_order")
        last_start = span.start_sample
        identity = (span.label, span.start_sample, span.end_sample)
        if identity in seen:
            continue
        seen.add(identity)
        events.append((span.start_sample, span.label, 1))
        events.append((span.end_sample, span.label, -1))
    events.sort()
    regions = []
    active = {}
    def add_region(lo, hi):
        if lo >= hi:
            return
        if not active:
            kind, label = "gap", None
        elif len(active) == 1:
            kind, label = "single", next(iter(active))
        else:
            kind, label = "overlap", None
        if regions and regions[-1].end == lo and (regions[-1].kind, regions[-1].label) == (kind, label):
            prior = regions[-1]
            regions[-1] = _Region(prior.start, hi, kind, label)
        else:
            regions.append(_Region(lo, hi, kind, label))
    previous = 0
    i = 0
    while i < len(events):
        if i % 128 == 0:
            _cancel(check)
        point = events[i][0]
        add_region(previous, point)
        while i < len(events) and events[i][0] == point:
            if i % 128 == 0:
                _cancel(check)
            _, label, delta = events[i]
            count = active.get(label, 0) + delta
            if count < 0:
                fail("speaker_span_invalid")
            if count:
                active[label] = count
            else:
                active.pop(label, None)
            i += 1
        previous = point
    add_region(previous, total)
    return tuple(regions), tuple(region.end for region in regions)


def _time(token, total, collar_samples, previous_start, previous_end):
    flags = []
    def bound(value):
        if value is None:
            return None
        if type(value) is not int or value < -collar_samples or value > total + collar_samples:
            flags.append("malformed_time")
            return None
        if value < 0 or value > total:
            flags.append("clamped_time")
            return min(total, max(0, value))
        return value
    start, end = bound(token.start_sample), bound(token.end_sample)
    if start is None or end is None:
        flags.append("incomplete_time")
    if start is not None and end is not None and end <= start:
        flags.append("nonpositive_time")
        end = None
    if start is not None and previous_start is not None and start < previous_start:
        flags.append("nonmonotonic_time")
        start = None
    if end is not None and previous_end is not None and end < previous_end:
        flags.append("nonmonotonic_time")
        end = None
    if start is not None and end is not None and end <= start:
        flags.append("nonpositive_time")
        end = None
    return _Time(start, end, tuple(dict.fromkeys(flags)))


def _floor_ms(samples, rate):
    return samples * 1000 // rate


def _ceil_ms(samples, rate):
    return (samples * 1000 + rate - 1) // rate


def _point(sample, segments, starts, rate):
    if sample is None:
        return None
    idx = max(0, bisect_right(starts, sample) - 1)
    s = segments[idx]
    local = sample - s.pcm_start_sample
    offset = min(s.duration_ms, _floor_ms(local, rate))
    return MappedPoint(s.segment_id, s.clock_epoch, sample, local,
                       s.active_start_ms + offset,
                       None if s.pcm_epoch_anchor_ms is None else s.pcm_epoch_anchor_ms + offset)


def _map(lo, hi, segments, starts, rate, check):
    idx = max(0, bisect_right(starts, lo) - 1)
    pieces = []
    while idx < len(segments):
        if idx % 128 == 0:
            _cancel(check)
        s = segments[idx]
        a, b = max(lo, s.pcm_start_sample), min(hi, s.pcm_end_sample)
        if a < b:
            x, y = a - s.pcm_start_sample, b - s.pcm_start_sample
            start_ms = min(s.duration_ms, _floor_ms(x, rate))
            end_ms = min(s.duration_ms, _ceil_ms(y, rate))
            pieces.append(MappedInterval(s.segment_id, s.clock_epoch, a, b, x, y,
                                         s.active_start_ms + start_ms,
                                         s.active_start_ms + end_ms,
                                         None if s.pcm_epoch_anchor_ms is None else s.pcm_epoch_anchor_ms + start_ms,
                                         None if s.pcm_epoch_anchor_ms is None else s.pcm_epoch_anchor_ms + end_ms))
        if s.pcm_end_sample >= hi:
            break
        idx += 1
    return tuple(pieces)


def _coverage(lo, hi, regions, ends, collar, check):
    idx = bisect_right(ends, lo)
    counts = {}
    gap = overlap = False
    single_region = None
    region_count = 0
    while idx < len(regions) and regions[idx].start < hi:
        if idx % 128 == 0:
            _cancel(check)
        r = regions[idx]
        width = min(hi, r.end) - max(lo, r.start)
        if width > 0:
            region_count += 1
            if r.kind == "gap":
                gap = True
            elif r.kind == "overlap":
                overlap = True
            else:
                counts[r.label] = counts.get(r.label, 0) + width
                single_region = r
        idx += 1
    # Integer-only ratios, deterministic and conservative; overlap is not
    # double-counted as confidence for multiple speakers.
    best = max(counts.values(), default=0)
    ratio = best * 1000 // (hi - lo)
    winners = [label for label, count in counts.items() if count == best]
    candidate = winners[0] if len(winners) == 1 and ratio >= MIN_COVERAGE_PERMILLE and not overlap else None
    flags = []
    if overlap:
        flags.append("simultaneous_speakers")
    if gap:
        flags.append("silence_or_uncovered")
    if len(counts) > 1:
        flags.append("speaker_turn")
    if ratio < MIN_COVERAGE_PERMILLE:
        flags.append("insufficient_coverage")
    # The collar applies even to recording edges and between speech/gap.
    if single_region is not None and region_count == 1 and (
            lo - single_region.start < collar or single_region.end - hi < collar):
        flags.append("boundary_collar")
    return candidate, ratio, tuple(flags)


def align_speakers(*, segments: tuple[SegmentClock, ...], tokens: tuple[Token, ...],
                   speaker_spans: tuple[SpeakerSpan, ...], sample_rate: int = 16_000,
                   collar_ms: int = 200, cancelled: Callable[[], bool] | None = None) -> Alignment:
    """Pure bounded entry point. Returns complete stable groups or safe error.

    Times are PCM samples, not provider milliseconds or global wall time.
    No inferred word duration, no inferred speaker through gap/break/overlap.
    A cancellation has no side effects and yields no partial result.
    """
    _cancel(cancelled)
    if not _integer(sample_rate, 8_000, 48_000) or not _integer(collar_ms, 150, 250):
        fail("invalid_alignment_config")
    total, starts = _validate_segments(segments, sample_rate, cancelled)
    _validate_tokens(tokens, cancelled)
    regions, ends = _regions(speaker_spans, total, cancelled)
    collar = (collar_ms * sample_rate + 999) // 1000
    groups = []
    pieces = []
    boundary_flags = []
    group_chars = 0
    previous_start = previous_end = None
    prior_group_index = None
    prior_group_end = None

    def flush():
        nonlocal group_chars, prior_group_index, prior_group_end
        if not pieces:
            return
        _cancel(cancelled)
        # BPE group is a word-like source unit, not a language-dependent
        # reconstructed word boundary or an invented internal timestamp.
        flags = list(boundary_flags)
        for _, timing in pieces:
            flags.extend(timing.reasons)
        flags = list(dict.fromkeys(flags))
        text = "".join(token.text for token, _ in pieces)
        if not text.strip():
            flags.append("non_speech_text")
        lo, hi = pieces[0][1].start, pieces[-1][1].end
        if lo is not None and hi is not None and hi > lo and prior_group_end is not None and lo < prior_group_end:
            flags.append("overlapping_group_time")
            # Both adjacent timings are suspect, not just the later group.
            prior = groups[prior_group_index]
            groups[prior_group_index] = replace(prior, speaker=None, candidate=None,
                                                dominant_coverage_permille=None, attribution="unknown",
                                                reasons=tuple(dict.fromkeys((*prior.reasons, "overlapping_group_time"))))
        if lo is None or hi is None or hi <= lo:
            flags.append("duration_unknown")
            # An available start point is kept; do not fabricate end.
            if lo is not None and hi is not None and hi <= lo:
                hi = None
        anchor = _point(lo, segments, starts, sample_rate)
        mapped = ()
        candidate = speaker = None
        ratio = None
        if lo is not None and hi is not None and hi > lo:
            if (hi - lo) * 1000 > MAX_GROUP_MS * sample_rate:
                flags.append("group_duration_limit")
            elif bisect_right(starts, hi - 1) - bisect_right(starts, lo) + 1 > MAX_GROUP_SEGMENTS:
                flags.append("mapping_limit")
            else:
                mapped = _map(lo, hi, segments, starts, sample_rate, cancelled)
                if len(mapped) != 1:
                    flags.append("segment_boundary")
                else:
                    s = segments[bisect_right(starts, lo) - 1]
                    if lo - s.pcm_start_sample < collar or s.pcm_end_sample - hi < collar:
                        flags.append("segment_boundary_collar")
                # Timing anomalies and boundaries are not eligible for labels.
                if not flags or set(flags) <= {"word_boundary_approximate", "segment_boundary_collar"}:
                    candidate, ratio, coverage_flags = _coverage(lo, hi, regions, ends, collar, cancelled)
                    flags.extend(coverage_flags)
                    if candidate is not None and not coverage_flags and "segment_boundary_collar" not in flags:
                        speaker = candidate
        # An estimated word boundary is disclosed but does not upgrade this
        # heuristic to exact confidence or an identified person.
        if lo is not None and hi is not None and hi > lo:
            prior_group_index = len(groups)
            prior_group_end = max(hi, prior_group_end or 0)
        groups.append(Group(text,
                            tuple(token.token_id for token, _ in pieces), lo, hi,
                            anchor, mapped, speaker, candidate, ratio,
                            "heuristic" if speaker is not None else "unknown",
                            tuple(dict.fromkeys(flags))))
        pieces.clear()
        boundary_flags.clear()
        group_chars = 0

    for index, token in enumerate(tokens):
        if index % 128 == 0:
            _cancel(cancelled)
        inferred = token.word_start is None
        leading_space = token.text[0].isspace()
        starts_word = token.word_start is True or (inferred and leading_space)
        if pieces and starts_word:
            flush()
        if inferred or len(token.text.split()) > 1:
            boundary_flags.append("word_boundary_approximate")
        if token.word_start is False and leading_space:
            boundary_flags.append("word_boundary_conflict")
        if not pieces and token.word_start is False:
            boundary_flags.append("orphan_subword")
        group_chars += len(token.text)
        if len(pieces) >= MAX_GROUP_TOKENS or group_chars > MAX_GROUP_CHARS:
            fail("word_group_limit")
        timing = _time(token, total, collar, previous_start, previous_end)
        # Untrusted/clamped values cannot poison subsequent valid timestamps.
        if "malformed_time" not in timing.reasons and "clamped_time" not in timing.reasons:
            if timing.start is not None:
                previous_start = timing.start
            if timing.end is not None:
                previous_end = timing.end
        pieces.append((token, timing))
    flush()
    _cancel(cancelled)
    return Alignment(ALGORITHM, sample_rate, collar_ms, tuple(groups))
