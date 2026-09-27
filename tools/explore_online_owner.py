from audit_static import PE,GAME,ROOT
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
import re,json,struct
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64)
lines=[]
# Search writes of pointer field +0x340 in the game module code (not engine).
for s in p.sections:
 if not s['executable']:continue
 raw=p.data[s['raw']:s['raw']+s['raw_size']]
 for m in re.finditer(rb'[\x48\x4c]\x89[\x80-\xbf]\x40\x03\x00\x00',raw):
  r=s['rva']+m.start()
  if not (0x6e00000<r<0x7150000 or 0xb000000<r<0xb400000):continue
  fn=p.function(r)
  if not fn:continue
  lines.append('CANDIDATE '+hex(r)+' FUNCTION '+hex(fn[0]))
  for i in md.disasm(p.read(fn[0],fn[1]-fn[0]),p.base+fn[0]):
   if r-90<=i.address-p.base<=r+35:lines.append(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str}')
text='\n'.join(lines);print(text);(ROOT/'reports/online_field_writes.txt').write_text(text)
