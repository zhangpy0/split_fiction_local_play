"""Disk-only exact-build reference explorer."""
import sys,re,struct,json
from audit_static import PE,GAME,ROOT
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
targets={}
for term in sys.argv[1:]:
 rows=p.find(term)
 for row in rows:targets.setdefault(row['rva'],[]).append(term)
 print(term,[(hex(r['rva']),r['encoding']) for r in rows])
refs=[]
for s in p.sections:
 if not s['executable']:continue
 data=p.data[s['raw']:s['raw']+s['raw_size']]
 for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}',data):
  r=s['rva']+m.start();t=r+7+struct.unpack_from('<i',m.group(),3)[0]
  if t in targets:
   fn=p.function(r);refs.append(dict(at=hex(r),terms=targets[t],function=hex(fn[0]) if fn else None))
print(json.dumps(refs,indent=2))
