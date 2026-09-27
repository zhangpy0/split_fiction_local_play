"""Targeted read-only profiles for the Split Fiction input-port study."""
import json,re,struct
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from capstone.x86_const import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP
from audit_static import PE,ROOT,GAME

def main():
    pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64);md.detail=True
    tables={}
    for name,start,end in [('input_component',0xe635440,0xe635948),('identity',0xe6803d0,0xe680718)]:
        rows=[]
        for slot in range(start,end,8):
            target=struct.unpack('<Q',pe.read(slot,8))[0]-pe.base
            if 0xb100000<=target<0xb300000:rows.append({'slot':hex(slot),'offset':hex(slot-start),'target':hex(target)})
        tables[name]=rows
    outputs={}
    profiles={'viewport_key':(0xb291010,0xb29164f),'viewport_axis':(0xb290c30,0xb291006),'base_key':(0x5784160,0x57846d0),'base_axis':(0x57847f0,0x5784cb0),'component_axis':(0xb17eda0,0xb17ef8c),'identity_type':(0xb1a2790,0xb1a27ca),'online_identity':(0xb1e5ba0,0xb1e5bed),'component_key':(0xb180930,0xb180d4d),'component_type':(0xb181160,0xb181172),'component_type_set':(0xb181180,0xb18118d),'keyboard_device':(0x2a53a10,0x2a53a1a),'component_tick':(0xb17e070,0xb17e1ce),'viewport_constructor':(0x70a8600,0x70a86aa),'identity_last_device':(0xb1a2440,0xb1a2444),'identity_reset_flag':(0xb1a2450,0xb1a2455),'gs_handler':(0xcb860c8,0xcb860e5),'component_registration':(0x6f74280,0x6f744c8),'online_registration':(0x6fdc250,0x6fde5e8)}
    for name,(a,b) in profiles.items():
        ins=list(md.disasm(pe.read(a,b-a),pe.base+a));fixups=[]
        for i in ins:
            for op in i.operands:
                if op.type==X86_OP_MEM and op.mem.base==X86_REG_RIP:fixups.append({'instruction':hex(i.address-pe.base),'target':hex(i.address+i.size+op.mem.disp-pe.base),'kind':'rip'})
            if i.mnemonic in ['call','jmp'] or i.mnemonic.startswith('j'):
                if i.operands and i.operands[0].type==X86_OP_IMM:
                    target=i.operands[0].imm-pe.base
                    if not a<=target<b:fixups.append({'instruction':hex(i.address-pe.base),'target':hex(target),'kind':'branch','width':i.imm_size})
        unwind=[]
        for begin,end,u in pe.functions:
            if a<=begin<b:
                h=pe.read(u,4);flags=h[0]>>3;n=(4+h[2]*2+3)&~3
                row={'begin':hex(begin),'end':hex(end),'unwind':hex(u),'version':h[0]&7,'flags':flags,'codes':h[2]}
                if flags&4:row['chain']=[hex(x) for x in struct.unpack('<III',pe.read(u+n,12))]
                if flags&3:row['handler_rva']=hex(struct.unpack('<I',pe.read(u+n,4))[0])
                unwind.append(row)
        outputs[name]={'boundary_scope':('inspection window; not a validated whole function' if name in ['base_key','base_axis','viewport_constructor'] else 'bounded disassembly range'),'rva':hex(a),'end':hex(b),'bytes':b-a,'decoded_bytes':sum(i.size for i in ins),'relocations':fixups,'unwind':unwind}
        (ROOT/'reports/disasm'/f'{name}.txt').write_text('\n'.join(f'{i.address-pe.base:08x} {i.bytes.hex(" "):44} {i.mnemonic} {i.op_str}' for i in ins)+'\n')
    (ROOT/'reports/native_profiles.json').write_text(json.dumps({'exe_sha256':__import__('hashlib').sha256(pe.data).hexdigest(),'tables':tables,'profiles':outputs},indent=2)+'\n')
    print(json.dumps({'tables':tables,'profiles':{k:{'rva':v['rva'],'bytes':v['bytes'],'relocations':len(v['relocations']),'unwind':v['unwind']} for k,v in outputs.items() if k.startswith('viewport')}},indent=2))
if __name__=='__main__':main()
