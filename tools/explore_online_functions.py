from audit_static import PE,GAME,ROOT
import struct,re,json
from capstone import Cs,CS_ARCH_X86,CS_MODE_64
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');md=Cs(CS_ARCH_X86,CS_MODE_64)
for a in [0xe612aa0]:
 print(hex(a),p.read(a-20,200).decode('utf-16le','replace').split('\0')[:10])
terms=['Menu_AddLocalPlayerToLobby','Menu_AddLocalIdentityToLobby','HazeOnlineBase','HazeOnlineSystem','HazeOnlineManager']
for t in terms:
 for row in p.find(t):
  target=row['rva']
  print(t,hex(target))
  at=0;needle=struct.pack('<Q',p.base+target)
  while True:
   at=p.data.find(needle,at)
   if at<0:break
   r=p.rva(at);print('pointer',hex(r or 0),p.data[at:at+24].hex());at+=8
