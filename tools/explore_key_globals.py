from audit_static import PE,GAME
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
import re,struct
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64)
terms=['MouseX','MouseY','LeftMouseButton','RightMouseButton','MiddleMouseButton','ThumbMouseButton','ThumbMouseButton2','MouseWheelAxis','MouseScrollUp','MouseScrollDown']
targets={row['rva']:term for term in terms for row in p.find(term) if row['encoding']=='utf-16le'}
for s in p.sections:
 if not s['executable']:continue
 data=p.data[s['raw']:s['raw']+s['raw_size']]
 for m in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d][\s\S]{4}',data):
  r=s['rva']+m.start();t=r+7+struct.unpack_from('<i',m.group(),3)[0]
  if t in targets and 0x2e6c410<r<0x2e8f3f1:
   print(targets[t],hex(r))
   print('\n'.join(f'{i.address-p.base:08x} {i.mnemonic} {i.op_str}' for i in md.disasm(p.read(r,120),p.base+r)))
 for m in re.finditer(rb'\x88\x91\x21\x01\x00\x00',data):
  r=s['rva']+m.start(); print('TYPEWRITE',hex(r),p.function(r))
