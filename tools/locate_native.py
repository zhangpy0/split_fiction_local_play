"""Locate static string/code references; candidates require disassembly review."""
import json,re,struct
from pathlib import Path
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from audit_static import PE,ROOT,GAME

def main():
    pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');out=ROOT/'reports'
    md=Cs(CS_ARCH_X86,CS_MODE_64)
    terms=['HazeInputComponent','HazeViewportClient','HazePlayerIdentity','GetControllerType','NetSyncControlType','IsUsingGamePad','OnInputTakenFromController','GetPlayerForInput','GetLocalIdentityAssociatedWithInputDevice','as-ignore-precompiled-data','Haze.SendAllInputToBothPlayers','InputKey','InputAxis','KeyboardInputDevice','5.2.','5.3.','5.4.','5.5.','5.6.']
    targets={};locations={};near_strings={}
    for term in terms:
        locations[term]=pe.find(term)
        for row in locations[term]:
            targets.setdefault(row['rva'],[]).append(term)
            if term.startswith('5.'):
                off=row['offset'];near_strings[hex(row['rva'])]=pe.data[max(0,off-32):off+180].decode(row['encoding'],'replace')
    for row in pe.imports():
        if re.search('RawInput',row['symbol']):targets[row['iat_rva']]=['IAT:'+row['symbol']]
    refs=[]
    for s in pe.sections:
        if not s['executable']:continue
        data=pe.data[s['raw']:s['raw']+s['raw_size']]
        patterns=[(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}',3,7),(rb'\xff[\x15\x25][\s\S]{4}',2,6)]
        for pattern,field,length in patterns:
            for m in re.finditer(pattern,data):
                rva=s['rva']+m.start();target=rva+length+struct.unpack_from('<i',m.group(),field)[0]
                if target not in targets:continue
                fn=pe.function(rva)
                refs.append({'rva':hex(rva),'target':hex(target),'terms':targets[target],'function':[hex(x) for x in fn] if fn else None})
    ptrrefs=[]
    for target,names in targets.items():
        p=struct.pack('<Q',pe.base+target);at=0
        while True:
            off=pe.data.find(p,at)
            if off<0:break
            rva=pe.rva(off)
            if rva is not None:
                raw=pe.data[max(0,off-16):off+40]
                ptrrefs.append({'rva':hex(rva),'terms':names,'target':hex(target),'context_hex':raw.hex()})
            at=off+8
    report={'scope':'static references, function bounds from PE exception directory','locations':locations,'code_refs':refs,'pointer_refs':ptrrefs,'engine_string_contexts':near_strings}
    (out/'native_xrefs.json').write_text(json.dumps(report,indent=2)+'\n')
    dis=out/'disasm';dis.mkdir(exist_ok=True)
    wanted={int(r['function'][0],16) for r in refs if r['function'] and any(t in ['HazeInputComponent','HazeViewportClient','HazePlayerIdentity','as-ignore-precompiled-data','IAT:RegisterRawInputDevices'] for t in r['terms'])}
    for begin in sorted(wanted):
        a,b,_=pe.function(begin)
        lines=[f'{i.address-pe.base:08x}  {i.bytes.hex(" "):44} {i.mnemonic} {i.op_str}' for i in md.disasm(pe.read(a,min(b-a,20000)),pe.base+a)]
        (dis/f'{a:08x}.txt').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'code_refs':refs,'pointer_refs':ptrrefs,'engine_string_contexts':near_strings},indent=2))
if __name__=='__main__':main()
