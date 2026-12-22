#!/usr/bin/env python3
"""SDF instance names to the simulation netlist's (scripts/gls/prep_netlist.py): the escaped hierarchy
characters of a flat name (\\. \\[ \\]) become '_'. OpenROAD writes every value as (min::max) with an empty
typical; Icarus annotates the typical value, so an empty one leaves the netlist at zero delay. The
typical is filled with the max (slow corner, setup: (min:max:max)) or the min (fast corner, hold:
(min:min:max)); ~6-7 % of the entries have min != max.
  python scripts/gls/sdf_names.py <in.sdf> <out.sdf> [max|min]      (default max)"""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
pick = sys.argv[3] if len(sys.argv) > 3 else 'max'
rep = r'(\1:\2:\2)' if pick == 'max' else r'(\1:\1:\2)'
with open(src) as f, open(dst, 'w') as o:
    for ln in f:
        ln = re.sub(r'\\[.\[\]]', '_', ln)
        o.write(re.sub(r'\((-?[\d.]+)::(-?[\d.]+)\)', rep, ln))
