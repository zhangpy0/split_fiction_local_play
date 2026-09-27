from audit_static import PE,GAME,ROOT
import struct,json
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');out={}
for r in range(0xe646350,0xe646620,8):
 v=struct.unpack('<Q',p.read(r,8))[0]-p.base
 if 0xe645e00<v<0xe646350:
  try: print(hex(r),p.string(v),p.read(r,64).hex())
  except:pass
for term in ['EHazeLobbyState::','EHazeLobbyNetwork::']:
 for row in p.find(term):
  if row['encoding']!='ascii':continue
  r=row['rva'];name=p.string(r);raw=struct.pack('<Q',p.base+r)
  at=p.data.find(raw)
  print('enum',name,hex(p.rva(at)) if at>=0 else '',p.data[at:at+16].hex() if at>=0 else '')
