from audit_static import PE,GAME,ROOT,cache_strings
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86_const import X86_OP_MEM,X86_REG_RIP
import re
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
lines=[]
for i in md.disasm(p.read(0x6bb9cd0,0x6030),p.base+0x6bb9cd0):
 if 0x6bbb1b0 <= i.address-p.base <= 0x6bbb850:
  note=[]
  for op in i.operands:
   if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
    at=i.address+i.size+op.mem.disp-p.base
    try:
     raw=p.read(at,160);v=raw.split(b'\0')[0]
     if len(v)>2 and all(32<=x<127 for x in v):note.append(v.decode())
    except ValueError:pass
  lines.append(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str} '+str(note))
print('\n'.join(lines))
print('ONLINE STRINGS')
raw=p.read(0xe674d00,0x700)
for m in re.finditer(rb'[\x20-\x7e]{5,}\x00',raw):print(hex(0xe674d00+m.start()),m.group()[:-1].decode())
(ROOT/'reports/device_binding_research.txt').write_text('\n'.join(lines))
