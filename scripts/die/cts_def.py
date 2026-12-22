#!/usr/bin/env python3
"""DEF of a placed database (quick DRC of the floorplan's special wires before routing):
  python scripts/die/cts_def.py <in.odb> <out.def>"""
import importlib.util, os, sys
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
argv = sys.argv[1:]; sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location('flow', os.path.join(REPO, 'scripts', 'sky130_flow.py'))
flow = importlib.util.module_from_spec(spec); spec.loader.exec_module(flow)
import openroadpy as o
d = flow.load(o, 'tt', odb=argv[0], macros=flow.BLOCKS['dram_die'].get('macros', ()))
d.writeDef(argv[1])
print('wrote', argv[1])
