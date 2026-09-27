"""Validate host constants against disassembly/reflection, and replay getters."""
import json,struct
from audit_static import PE,GAME,ROOT,sha
from replay_pipeline import Pipeline,EXPECTED_SHA
def main():
 pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');assert sha(pe.path)==EXPECTED_SHA
 p=Pipeline(pe);checks=[]
 def check(n,b):assert b,n;checks.append(n)
 check('FrameNumber wrapper reads expected global',p.rip_target(0x70978a1)==pe.base+0xf52b0b8)
 for at,offset,name in [(0xe646490,0x50,'LobbyState'),(0xe646410,0x51,'Network'),(0xe047980,0x40,'ViewportConsole'),(0xe0d31a0,0x78,'ViewportClient'),(0xe038680,0x38,'LocalPlayers')]:
  nameptr=struct.unpack('<Q',pe.read(at,8))[0]-pe.base
  check(name+' reflection name',pe.string(nameptr)==name)
  check(name+' reflection offset',struct.unpack('<I',pe.read(at+0x32,4))[0]==offset)
 for at,val,name in [(0xe647050,4,'EHazeLobbyState::Gameplay'),(0xe647510,0,'EHazeLobbyNetwork::Local')]:
  ptr,value=struct.unpack('<QQ',pe.read(at,16))
  check(name+' enum',pe.string(ptr-pe.base)==name and value==val)
 check('pause count native comparison',pe.read(0x6f6e952,7)==bytes.fromhex('83 b8 68 03 00 00 00'))
 c=p.components[0]
 p.w(c+0xe8,'Q',p.world);p.handlers.pop(pe.base+0x3c2b620,None)
 p.invoke(0x3c2b620,c);check('component world cached native getter',p.reg('RAX')==p.world)
 # Original component control virtual delegates to player's +2a0.
 p.invoke(0x54a15a0,c);check('component local control delegation',p.reg('RAX')==0)
 p.control[0]=2;p.invoke(0x54a15a0,c);check('component remote control delegation',p.reg('RAX')==2)
 report={'scope':'static reflection and Unicorn synthetic objects; no game launch','exe_sha256':EXPECTED_SHA,
 'passed':len(checks),'checks':checks,'instructions':p.instructions,
 'sources':{f:sha(ROOT/f) for f in ['tools/replay_host_profile.py','tools/replay_pipeline.py','tools/generate_adapter_profile.py']}}
 (ROOT/'reports/host_profile_replay.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':len(checks),'instructions':p.instructions}))
if __name__=='__main__':main()
