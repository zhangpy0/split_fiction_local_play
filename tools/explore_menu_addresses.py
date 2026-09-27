from audit_static import PE,GAME,ROOT
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86_const import X86_OP_MEM,X86_REG_RIP
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
lines=[]
for start,end,low,high in [(0x6fea160,0x6fea8a3,0x6fea620,0x6fea6b0),(0x6f8db20,0x6f8e7a2,0x6f8e0e0,0x6f8e23a),(0x6ff12c0,0x6ff170b,0x6ff1510,0x6ff15cb),(0x6f62470,0x6f626c0,0x6f62470,0x6f624e0)]:
 for i in md.disasm(p.read(start,end-start),p.base+start):
  if not low<=i.address-p.base<high:continue
  notes=[]
  for o in i.operands:
   if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP:notes.append(hex(i.address+i.size+o.mem.disp-p.base))
  lines.append(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str} '+str(notes))
print('\n'.join(lines));(ROOT/'reports/menu_binding_addresses.txt').write_text('\n'.join(lines))
