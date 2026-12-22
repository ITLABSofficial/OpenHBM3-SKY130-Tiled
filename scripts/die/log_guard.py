#!/usr/bin/env python3
"""Instant live guardrail scanner for OpenROAD PnR / STA / DRC / LVS logs."""
import re
import sys

PATTERNS = [
    ("ERROR", re.compile(r"\[ERROR[^\]]*\].*")),
    ("CONGESTION", re.compile(r"GRT-0116|GRT-0273|overflow:\s*[1-9]")),
    ("TIMING_FAIL", re.compile(r"RSZ-0062|RSZ-0064|Unable to repair")),
    ("MACRO_CROSS", re.compile(r"macro_crossings:.*")),
    ("POWER_HOOK", re.compile(r"power_hook:.*")),
    ("WNS_FINAL", re.compile(r"^\s*final\s*\|.*")),
    ("ANTENNA", re.compile(r"Found \d+ net violations|antenna repair stalled")),
]

def main():
    if len(sys.argv) < 2:
        sys.exit("usage: log_guard.py <logfile>")
    hits = []
    with open(sys.argv[1], errors="replace") as f:
        for i, line in enumerate(f, 1):
            s = line.strip()
            for tag, rx in PATTERNS:
                if rx.search(s):
                    hits.append((i, tag, s[:160]))
                    break
    for i, tag, s in hits[-40:]:
        print(f"L{i:05d} [{tag:11s}] {s}")
    print(f"--- log_guard: {len(hits)} flagged lines ---")

if __name__ == "__main__":
    main()
