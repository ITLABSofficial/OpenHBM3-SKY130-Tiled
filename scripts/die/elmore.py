#!/usr/bin/env python3
"""Elmore time constant of every load of one net from a SPEF (tree from the driver / port node).
  python scripts/die/elmore.py <spef> <net>"""
import re,collections,sys,math
spef, target = sys.argv[1], sys.argv[2]
names={};net=None;sect=None;C=collections.Counter();edges=collections.defaultdict(list);cc=collections.Counter()
for ln in open(spef):
    if ln.startswith('*NAME_MAP'): sect='map';continue
    if sect=='map':
        m=re.match(r'^\*(\d+)\s+(\S+)',ln)
        if m: names['*'+m.group(1)]=m.group(2).replace('\\','');continue
    if ln.startswith('*D_NET'):
        t=ln.split(); net=names.get(t[1],t[1]); sect='n';continue
    if net!=target: continue
    if ln.startswith('*CAP'): sect='c';continue
    if ln.startswith('*RES'): sect='r';continue
    if ln.startswith('*END'): break
    t=ln.split()
    if sect=='c':
        C[t[1]]+=float(t[-1])
        if len(t)==4: cc[t[1]]+=float(t[-1])
    elif sect=='r' and len(t)==4:
        a,b,r=t[1],t[2],float(t[3]); edges[a].append((b,r)); edges[b].append((a,r))
src=target if target in edges else [n for n in edges if ':' not in n][0]
par={src:None}; order=[src]; pr={}
for n in order:
    for m,r in edges[n]:
        if m not in par: par[m]=n; pr[m]=r; order.append(m)
down=collections.Counter()
for n in reversed(order):
    down[n]+=C[n]
    if par[n] is not None: down[par[n]]+=down[n]
el={src:0.0}
for n in order[1:]:
    el[n]=el[par[n]]+pr[n]*down[n]
# loads: nodes that are instance pins (name:pin with an instance part)
loads={n:v for n,v in el.items() if ':' in n and not n.startswith(target+':')}
w=max(loads.values()) if loads else max(el.values())
Ct=sum(C.values()); Cc=sum(cc.values())
print('%s: C %.3f pF (coupling %.3f), Elmore tau worst load %.3f ns, median %.3f ns' % (target, Ct, Cc, w*1e-3, sorted(loads.values())[len(loads)//2]*1e-3))
