"""Locate host semantic evidence, disk-only."""
import json,re,struct
from audit_static import PE,GAME,ROOT
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64)
terms=['GFrameNumber','GetFrameNumber','IsPausedForAnyReason','LobbyState','EHazeLobbyState','EHazeLobbyNetwork','Network']
targets={}
for term in terms:
 for row in p.find(term):
  if term=='Network' and row['encoding']!='utf-16le':continue
  targets[row['rva']]=term
refs=[]
for s in p.sections:
 if not s['executable']:continue
 data=p.data[s['raw']:s['raw']+s['raw_size']]
 for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}',data):
  r=s['rva']+m.start();t=r+7+struct.unpack_from('<i',m.group(),3)[0]
  if t not in targets:continue
  fn=p.function(r);refs.append({'term':targets[t],'rva':hex(r),'function':hex(fn[0]) if fn else None})
  if targets[t]!='Network':
   start=max(fn[0] if fn else r,r-70);size=min(250,(fn[1]-start) if fn else 250)
   (ROOT/'reports/disasm'/f'host_{r:08x}.txt').write_text('\n'.join(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str}' for i in md.disasm(p.read(start,size),p.base+start))+'\n')
(ROOT/'reports/host_candidates.json').write_text(json.dumps(refs,indent=2)+'\n')
print(json.dumps(refs,indent=2))
