"""Find consumer API registration references, disk only."""
import json,re,struct
from audit_static import PE,ROOT,GAME
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86_const import X86_OP_MEM,X86_REG_RIP
pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
terms=['WasActionStarted','WasActionStopped','IsActioning','GetAttributeVector2D']
targets={};refs=[]
for term in terms:
    for row in pe.find(term):
        # Only exact strings, not method names with suffix.
        tail=pe.read(row['rva']+len(term)*(2 if row['encoding']=='utf-16le' else 1),2)
        if tail[0]:continue
        targets[row['rva']]=term
for sec in pe.sections:
    if not sec['executable']:continue
    d=pe.data[sec['raw']:sec['raw']+sec['raw_size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}',d):
        r=sec['rva']+m.start();target=r+7+struct.unpack_from('<i',m.group(),3)[0]
        if target in targets:refs.append({'rva':hex(r),'term':targets[target],'fragment':pe.function(r)})
md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
blocks=[]
for row in refs:
    r=int(row['rva'],16);a=row['fragment'][0] if row['fragment'] else r;b=r+128
    lines=[]
    for i in md.disasm(pe.read(a,b-a),pe.base+a):
        if i.address-pe.base<r-96:continue
        annotations=[]
        for op in i.operands:
            if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:
                t=i.address+i.size+op.mem.disp-pe.base;annotations.append(hex(t))
                try:
                    s=pe.read(t,100).split(b'\0')[0]
                    if s and all(32<=x<127 for x in s):annotations.append(s.decode())
                except ValueError:pass
        lines.append(f'{i.address-pe.base:08x} {i.mnemonic} {i.op_str} '+' | '.join(annotations))
    blocks.append({**row,'inspection_window':lines})
(ROOT/'reports/consumer_candidates.json').write_text(json.dumps(blocks,indent=2)+'\n')
print(json.dumps(blocks,indent=2))
