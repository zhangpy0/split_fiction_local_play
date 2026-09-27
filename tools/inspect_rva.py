"""Disk-only RVA disassembly and pointer-table inspection, with function fragments."""
import argparse,json,struct
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from audit_static import PE,ROOT,GAME

def main():
    p=argparse.ArgumentParser();p.add_argument('rvas',nargs='+',type=lambda s:int(s,0));p.add_argument('--size',type=lambda s:int(s,0));p.add_argument('--pointers',action='store_true');a=p.parse_args()
    pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64)
    for rva in a.rvas:
        fn=pe.function(rva);size=a.size or (fn[1]-rva if fn else 128)
        if a.pointers:
            rows=[]
            for offset in range(0,size,8):
                value=struct.unpack('<Q',pe.read(rva+offset,8))[0];target=value-pe.base
                row=f'{rva+offset:08x} +{offset:04x}: {value:016x}'
                if 0<=target<pe.size:
                    tf=pe.function(target)
                    try:preview='; '.join(i.mnemonic+' '+i.op_str for i in list(md.disasm(pe.read(target,20),value))[:3])
                    except ValueError:preview=''
                    row+=f' => {target:08x} {preview}'
                rows.append(row)
        else:rows=[f'{i.address-pe.base:08x} {i.bytes.hex(" "):44} {i.mnemonic} {i.op_str}' for i in md.disasm(pe.read(rva,size),pe.base+rva)]
        text='\n'.join(rows)+'\n';dest=ROOT/'reports/disasm'/f'{rva:08x}{"_pointers" if a.pointers else ""}.txt';dest.write_text(text)
        print(f'RVA {rva:08x} pdata fragment {fn} bytes {size}\n'+text)
if __name__=='__main__':main()
