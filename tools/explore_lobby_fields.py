from audit_static import PE,GAME,ROOT
import struct,json
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
for term in ['LobbyState','Network','EHazeLobbyState::','EHazeLobbyNetwork::','HazeLobby']:
 rows=p.find(term);print(term,rows[:12])
 if term not in ['LobbyState','Network']:continue
 for row in rows:
  raw=struct.pack('<Q',p.base+row['rva']);at=0
  while True:
   off=p.data.find(raw,at)
   if off<0:break
   at=off+8;r=p.rva(off)
   if r and r>0xd000000:
    print('ptr',hex(r),p.data[off:off+64].hex())
