"""Exact native reflection metadata candidates for host UI guards."""
from audit_static import PE,GAME,ROOT
import struct,json
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');found=[]
for term in ['ViewportConsole','ConsoleState','GameViewportClient','ViewportClient','LocalPlayers','bIgnoreInput','World','GameInstance']:
 needle=term.encode()+b'\0';start=0
 while True:
  off=p.data.find(needle,start)
  if off<0:break
  start=off+len(needle)
  if off and p.data[off-1]!=0:continue
  r=p.rva(off)
  if r is None:continue
  ptr=struct.pack('<Q',p.base+r);at=0
  while True:
   pos=p.data.find(ptr,at)
   if pos<0:break
   at=pos+8;ref=p.rva(pos)
   if ref and 0xd000000<ref<0xf500000:
    raw=p.read(ref,64)
    if term in ['ViewportConsole','ConsoleState','LocalPlayers','bIgnoreInput','GameViewportClient','ViewportClient']:
     found.append({'name':term,'rva':hex(ref),'raw':raw.hex(),'offset_candidate':hex(struct.unpack_from('<I',raw,0x32)[0])})
(ROOT/'reports/ui_candidates.json').write_text(json.dumps(found,indent=2)+'\n')
print(json.dumps(found,indent=2))
