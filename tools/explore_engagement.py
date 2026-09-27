from audit_static import PE,GAME,ROOT
import struct
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
for term in ['EHazeIdentityEngagement::Engaged','EHazeIdentityEngagement::']:
 for row in p.find(term):
  if row['encoding']!='ascii':continue
  off=p.data.find(struct.pack('<Q',p.base+row['rva']))
  print(p.string(row['rva']),hex(p.rva(off) or 0),p.data[off:off+16].hex())
