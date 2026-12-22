#!/usr/bin/env python3
"""PDN ECO of a routed die block: the macro supply stubs from the west pads (VPP, VNWL, VPL, VBLP)
redrawn with scripts/die/floorplan.py macro_supply_stubs (via stack at MACRO_STACK), nothing else
touched (placement, signal routing, the other supply nets as routed).

die30 (SEAM_AUDIT F23): the 17 um VDDQ ring of die30 starts 4 um from the block edge, the macro
supply stacks were still drawn at 4 .. 8 um -> VDDQ shorted to VPP / VNWL / VPL / VBLP.

  python scripts/die/eco_macro_stubs.py IN_DIR OUT_DIR
IN_DIR/dram_die.odb -> OUT_DIR/dram_die.odb + dram_die.def; OUT_DIR/eco_macro_stubs.txt (report).
Checks: every shape of the four nets away from the via stack is unchanged (the metal-5 run only
starts further west), and no special shape of two supply nets touches another (special_shorts)."""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'die'))
import openroadpy as o  # noqa: E402

NETS = ('VPP', 'VNWL', 'VPL', 'VBLP')


def boxes(net):
    out = []
    for sw in net.getSWires():
        for b in sw.getWires():
            if b.isVia():
                v = b.getTechVia() or b.getBlockVia()
                out.append(('via:' + v.getName(), b.xMin(), b.yMin(), b.xMax(), b.yMax()))
            else:
                out.append((b.getTechLayer().getName(), b.xMin(), b.yMin(), b.xMax(), b.yMax()))
    return out


def main(src, dst):
    import floorplan as fp
    S = os.path.join(REPO, 'synth', 'sky130')
    t = o.Tech()
    t.readLef(S + '/lef/sky130_fd_sc_hd.tlef')
    t.readLef(S + '/lef/sky130_fd_sc_hd_merged.lef')
    for f in ('netlists/sky130/dram_macro/dram_macro_16x16x576.lef', 'netlists/sky130/phy_analog/sst_out.lef',
              'netlists/sky130/phy_analog/ct_rx.lef'):
        t.readLef(os.path.join(REPO, f))
    d = o.Design(t)
    d.readDb(os.path.join(src, 'dram_die.odb'))
    blk = d.getBlock()
    um = d.micronToDBU
    rep = []
    before = fp.special_shorts(blk)
    pairs = sorted({(a, b) for a, b, *_ in before})
    rep.append('before: %d touching shapes of different supply nets, net pairs %s' % (len(before), pairs))
    old = {nm: boxes(blk.findNet(nm)) for nm in NETS}
    odb = fp._odb()
    for nm in NETS:
        for sw in list(blk.findNet(nm).getSWires()):
            odb.dbSWire_destroy(sw)
    grid = {nm: fp._boxes(blk.findNet(nm)) for nm in ('VDD', 'VSS')}
    wires, bad = {}, []

    def wr(net):
        if net not in wires:
            wires[net] = fp._Wires(blk, net)
        return wires[net]
    mac = [i for i in blk.getInsts() if i.getName().replace('\\', '') in ('u_core.u_macro', 'u_core/u_macro')]
    if len(mac) != 1:
        raise SystemExit('eco: macro instance not found')
    fp.macro_supply_stubs(d, blk, mac[0], grid, wr, bad)
    if bad:
        raise SystemExit('eco: problems %s' % bad)
    new = {nm: boxes(blk.findNet(nm)) for nm in NETS}
    # away from the stack (x > 9 um) everything as before, the metal-5 run starting at the new x
    old_x5, new_x5 = um(4.0), um(fp.MACRO_STACK[0])
    for nm in NETS:
        def far(lst, x5):
            return sorted(('met5', -1) + b[2:] if (b[0] == 'met5' and b[1] == x5) else b
                          for b in lst if b[3] > um(9.0))
        same = far(old[nm], old_x5) == far(new[nm], new_x5)
        st_old = [b for b in old[nm] if b[0] == 'met4' and b[3] <= um(9.0)]
        st_new = [b for b in new[nm] if b[0] == 'met4' and b[3] <= um(9.0)]
        rep.append('%-4s shapes %d -> %d; via stack met4 %s -> %s um; shapes away from the stack unchanged: %s' % (
            nm, len(old[nm]), len(new[nm]),
            [(b[1] / 1000, b[2] / 1000, b[3] / 1000, b[4] / 1000) for b in st_old][:1],
            [(b[1] / 1000, b[2] / 1000, b[3] / 1000, b[4] / 1000) for b in st_new][:1], same))
        if not same:
            fo, fn = set(far(old[nm], old_x5)), set(far(new[nm], new_x5))
            rep.append('  only before: %s\n  only after: %s' % (sorted(fo - fn)[:6], sorted(fn - fo)[:6]))
            raise SystemExit('eco: %s changed away from the stack\n%s' % (nm, '\n'.join(rep)))
    after = fp.special_shorts(blk)
    rep.append('after: %d touching shapes of different supply nets %s' % (len(after), after[:5]))
    if after:
        raise SystemExit('eco: shorts remain\n' + '\n'.join(rep))
    os.makedirs(dst, exist_ok=True)
    d.writeDb(os.path.join(dst, 'dram_die.odb'))
    d.writeDef(os.path.join(dst, 'dram_die.def'))
    open(os.path.join(dst, 'eco_macro_stubs.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
