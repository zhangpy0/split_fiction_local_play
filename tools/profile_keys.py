"""Named native key profile. Disk reads only."""
import json,re,struct
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
from audit_static import PE,GAME,ROOT,sha
def main():
 p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe'); md=Cs(CS_ARCH_X86,CS_MODE_64)
 targets={0x2e91fb0:'key_from_codes',0x2e914d0:'key_manager_get'}
 refs=[]
 for s in p.sections:
  if not s['executable']:continue
  data=p.data[s['raw']:s['raw']+s['raw_size']]
  for m in re.finditer(rb'\xe8[\s\S]{4}',data):
   r=s['rva']+m.start();t=r+5+struct.unpack_from('<i',m.group(),1)[0]
   if t in targets:
    fn=p.function(r);refs.append(dict(rva=hex(r),target=targets[t],function=[hex(x) for x in fn] if fn else None))
 names={'key_from_codes':(0x2e91fb0,0x333),'key_manager_get':(0x2e914d0,0x192),'key_assign':(0x2e8fa10,0xa0),'key_details':(0x2e90e60,0xb0),'key_destroy':(0x2e6a620,0x80)}
 for name,(r,n) in names.items():
  (ROOT/'reports/disasm'/f'{name}.txt').write_text('\n'.join(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str}' for i in md.disasm(p.read(r,n),p.base+r))+'\n')
 report={'sha256':sha(p.path),'manager_global':'0x0f966d10','key_from_codes_rva':'0x02e91fb0','references':refs}
 (ROOT/'reports/key_profile.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps(report,indent=2))
if __name__=='__main__':main()
