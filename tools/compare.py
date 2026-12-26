import json, sys
a=json.load(open(sys.argv[1])); b=json.load(open(sys.argv[2]))
diffs=0
for st in a:
    A={k:(v,sz) for k,v,sz in a[st] if "service-block" not in k}; B={k:(v,sz) for k,v,sz in b.get(st,[]) if "service-block" not in k}
    d=[k for k in set(A)|set(B) if A.get(k)!=B.get(k)]
    if d: diffs+=len(d); print(st, len(d), "differences, e.g.", [x[-70:] for x in d[:2]])
print("TOTAL differences (service colour hues are random per run and ignored):", diffs)
