#!/usr/bin/env python3
"""Functional Verilog models of the sky130_fd_sc_hd cells, generated from the Liberty file (its
pin functions, three-state conditions, flip-flop and latch groups), with a specify block per cell
so that an SDF file from the routed design annotates the delays. Only the cells a netlist uses
(or all): fill / decap / tap / diode cells become empty modules.

  python scripts/gls/lib2v.py <liberty> <out.v> [netlist.v ...]
"""
import re
import sys


def parse(text):
    """minimal Liberty reader: nested groups {name, args, attrs, groups}"""
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    text = text.replace('\\\n', ' ')
    tok = re.findall(r'"[^"]*"|[{}();:,]|[^\s{}();:,"]+', text)
    pos = 0

    def group(name, args):
        nonlocal pos
        g = dict(name=name, args=args, attrs={}, groups=[])
        while pos < len(tok):
            t = tok[pos]
            if t == '}':
                pos += 1
                return g
            # name ( args ) { | ; ,  or name : value ;
            nm = t
            pos += 1
            if pos < len(tok) and tok[pos] == ':':
                pos += 1
                val = []
                while tok[pos] != ';':
                    val.append(tok[pos])
                    pos += 1
                pos += 1
                g['attrs'][nm] = ' '.join(val).strip('"')
            elif pos < len(tok) and tok[pos] == '(':
                pos += 1
                a = []
                while tok[pos] != ')':
                    if tok[pos] != ',':
                        a.append(tok[pos].strip('"'))
                    pos += 1
                pos += 1
                if pos < len(tok) and tok[pos] == '{':
                    pos += 1
                    g['groups'].append(group(nm, a))
                elif pos < len(tok) and tok[pos] == ';':
                    pos += 1
            else:
                continue
        return g
    # skip to "library ("
    while tok[pos] != 'library':
        pos += 1
    pos += 1
    while tok[pos] != '{':
        pos += 1
    pos += 1
    return group('library', [])


def vexpr(f):
    """Liberty boolean -> Verilog"""
    f = f.replace('!', '~').replace('+', '|').replace('*', '&')
    # implicit AND: two operands separated by spaces
    f = re.sub(r'([\w\)])\s+(?=[\w~\(])', r'\1 & ', f)
    return f


def model(cell):
    nm = cell['args'][0]
    pins = [g for g in cell['groups'] if g['name'] == 'pin']
    ports = [(p['args'][0], p['attrs'].get('direction', 'input')) for p in pins]
    body, outs, ins = [], [], []
    for p in pins:
        pn, d = p['args'][0], p['attrs'].get('direction', 'input')
        (outs if d in ('output', 'inout') else ins).append(pn)
    ff = [g for g in cell['groups'] if g['name'] == 'ff']
    lt = [g for g in cell['groups'] if g['name'] == 'latch']
    for g, kind in [(x, 'ff') for x in ff] + [(x, 'latch') for x in lt]:
        iq, iqn = g['args'][0], g['args'][1]
        a = g['attrs']
        body.append('  reg %s; wire %s = ~%s;' % (iq, iqn, iq))
        clr, pre = a.get('clear'), a.get('preset')
        if kind == 'ff':
            body.append('  wire _c = %s;' % vexpr(a['clocked_on']))
            ev = ['posedge _c']
            if clr:
                body.append('  wire _r = %s;' % vexpr(clr)); ev.append('posedge _r')
            if pre:
                body.append('  wire _s = %s;' % vexpr(pre)); ev.append('posedge _s')
            st = '  always @(%s)\n    ' % ' or '.join(ev)
            chain = []
            if clr and pre:
                chain.append('if (_r && _s) %s <= 1\'b%d;' % (iq, 1 if a.get('clear_preset_var1') == 'H' else 0))
            if clr:
                chain.append('if (_r) %s <= 1\'b0;' % iq)
            if pre:
                chain.append('if (_s) %s <= 1\'b1;' % iq)
            chain.append('%s <= %s;' % (iq, vexpr(a['next_state'])))
            body.append(st + '\n    else '.join(chain))
        else:
            body.append('  wire _e = %s;' % vexpr(a['enable']))
            if clr:
                body.append('  wire _r = %s;' % vexpr(clr))
            if pre:
                body.append('  wire _s = %s;' % vexpr(pre))
            chain = []
            if clr:
                chain.append('if (_r) %s = 1\'b0;' % iq)
            if pre:
                chain.append('if (_s) %s = 1\'b1;' % iq)
            chain.append('if (_e) %s = %s;' % (iq, vexpr(a['data_in'])))
            body.append('  always @*\n    ' + '\n    else '.join(chain))
    for p in pins:
        pn, d = p['args'][0], p['attrs'].get('direction', 'input')
        f = p['attrs'].get('function')
        if d in ('output', 'inout') and f:
            ts = p['attrs'].get('three_state')
            if ts:
                body.append('  assign %s = (%s) ? 1\'bz : (%s);' % (pn, vexpr(ts), vexpr(f)))
            else:
                body.append('  assign %s = %s;' % (pn, vexpr(f)))
    spec = []
    for o in outs:
        for i in ins:
            spec.append('    (%s => %s) = (0, 0);' % (i, o))
    v = ['module %s (%s);' % (nm, ', '.join(p for p, _ in ports))]
    for p, d in ports:
        v.append('  %s %s;' % (dict(output='output', inout='inout').get(d, 'input'), p))
    v += body
    if spec and (body):
        v += ['  specify'] + spec + ['  endspecify']
    v.append('endmodule')
    return '\n'.join(v)


def main():
    lib, out = sys.argv[1], sys.argv[2]
    used = None
    if len(sys.argv) > 3:
        used = set()
        for f in sys.argv[3:]:
            used |= set(re.findall(r'\b(sky130_fd_sc_hd__\w+)\s+\S+\s*\(', open(f).read()))
    L = parse(open(lib).read())
    cells = [g for g in L['groups'] if g['name'] == 'cell']
    mods = [model(c) for c in cells if used is None or c['args'][0] in used]
    open(out, 'w').write('// generated by scripts/gls/lib2v.py from %s\n`timescale 1ns/1ps\n' % lib + '\n\n'.join(mods) + '\n')
    print('%d cell models -> %s' % (len(mods), out))


if __name__ == '__main__':
    main()
