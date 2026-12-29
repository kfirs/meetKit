"""Synthetic interval-arithmetic benchmark: no user data or ASR/diarization calls."""
import dataclasses
import hashlib
import json
import platform
import statistics
import sys
import time
import tracemalloc

from backend.speaker_alignment import SegmentClock, SpeakerSpan, Token, align_speakers

# Predefined desktop screening targets; not phone or production guarantees.
TARGET_S = 2
TARGET_PEAK_MIB = 20


def main():
    sm = lambda ms: ms * 16
    segments = tuple(SegmentClock(f"seg{i}", "epoch", sm(i*60000), sm((i+1)*60000), i*60000,
                                  60000, i*61000, i*61000+60000) for i in range(45))
    tokens = tuple(Token(i, " word", sm(i*400+250), sm(i*400+350), True) for i in range(6750))
    spans = tuple(SpeakerSpan(f"speaker_{i%3}", sm(i*10000), sm((i+1)*10000)) for i in range(270))
    args = dict(segments=segments, tokens=tokens, speaker_spans=spans)
    times, hashes = [], []
    for _ in range(5):
        before = time.perf_counter()
        result = align_speakers(**args)
        times.append(time.perf_counter() - before)
        hashes.append(hashlib.sha256(json.dumps(dataclasses.asdict(result), ensure_ascii=False,
                                    sort_keys=True,separators=(",",":")).encode()).hexdigest())
    assert len(set(hashes)) == 1
    tracemalloc.start()
    result = align_speakers(**args)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    receipt = {
        "scope": "Pure synthetic alignment arithmetic only; not recording, model, ASR inference, real diarization, Android, battery, or real user data. Desktop shared CPU, no claim of production throughput.",
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "input": {"duration_seconds": 2700, "groups": len(tokens), "segments": len(segments),
                  "speaker_spans": len(spans)},
        "targets": {"each_run_seconds_under": TARGET_S, "traced_peak_mib_under": TARGET_PEAK_MIB},
        "runs_seconds": times, "median_seconds": statistics.median(times), "max_seconds": max(times),
        "traced_peak_bytes_excluding_input": peak, "traced_current_bytes_excluding_input": current,
        "unknown_groups": sum(x.speaker is None for x in result.groups),
        "heuristic_groups": sum(x.speaker is not None for x in result.groups),
        "canonical_equal_sha256_all_five": hashes[0],
        "pass": max(times) < TARGET_S and peak < TARGET_PEAK_MIB * 1024 * 1024,
    }
    print(json.dumps(receipt, indent=2))
    return int(not receipt["pass"])


if __name__ == "__main__":
    raise SystemExit(main())
