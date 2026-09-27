"""Bounded candidate search for native weak object assignment/resolution."""
import re,struct,json
from audit_static import PE,GAME,ROOT
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64)
out=[]
for s in p.sections:
 if not s['executable']:continue
 data=p.data[s['raw']:s['raw']+s['raw_size']]
 for m in re.finditer(rb'\x8b[\x42\x4a\x52\x5a\x72\x7a]\x0c',data):
  at=s['rva']+m.start();fn=p.function(at)
  if not fn or fn[1]-fn[0]>600:continue
  raw=p.read(fn[0],fn[1]-fn[0])
  ins=list(md.disasm(raw,p.base+fn[0]))
  txt='\n'.join(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str}' for i in ins)
  if ('0x10' in txt and ('shr ' in txt or 'sar ' in txt)) or ('call' in txt and len(raw)<160):
   out.append((fn[0],txt))
unique={r:txt for r,txt in out if r<0x2f00000 and "call 0x142e310b0" in txt}
unique=dict(list(unique.items())[:12])
for r,txt in unique.items():(ROOT/'reports/disasm'/f'weak_candidate_{r:08x}.txt').write_text(txt+'\n')
(ROOT/'reports/weak_candidates.json').write_text(json.dumps([hex(r) for r in unique],indent=2)+'\n')
print(json.dumps({'candidate_count':len(unique)}))
