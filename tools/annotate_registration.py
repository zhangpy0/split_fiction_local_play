import json,struct,re
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86_const import X86_OP_MEM,X86_REG_RIP
from audit_static import PE,ROOT,GAME
pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
for name,a,b in [('online_registration',0x6fdc250,0x6fde5e8),('input_registration',0x6f74280,0x6f744c8)]:
    lines=[]
    for i in md.disasm(pe.read(a,b-a),pe.base+a):
        annotations=[]
        for op in i.operands:
            if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                rva=i.address+i.size+op.mem.disp-pe.base
                annotations.append('RVA '+hex(rva))
                try:
                    raw=pe.read(rva,200)
                    ascii=raw.split(b'\0')[0]
                    if len(ascii)>3 and all(32<=x<127 for x in ascii):annotations.append(ascii.decode())
                except ValueError:pass
        lines.append(f'{i.address-pe.base:08x} {i.mnemonic} {i.op_str}  '+ ' | '.join(annotations))
    (ROOT/'reports/disasm'/f'{name}_annotated.txt').write_text('\n'.join(lines)+'\n')
print('annotations saved')
