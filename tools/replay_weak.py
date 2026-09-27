"""Execute native serial allocation against synthetic chunked UObject storage."""
import json
from audit_static import PE,GAME,ROOT,sha
from replay_pipeline import Pipeline,EXPECTED_SHA
def main():
 pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');assert sha(pe.path)==EXPECTED_SHA
 p=Pipeline(pe);chunks=p.alloc(16);chunk0=p.alloc(0x10000*24);chunk1=p.alloc(3*24)
 p.w(chunks,'QQ',chunk0,chunk1)
 p.w(p.rip_target(0x2e310cb),'Q',chunks);p.w(p.rip_target(0x2e310b6),'i',0x10003)
 p.w(p.rip_target(0x2e310ef),'i',2000)
 checks=[]
 def check(name,b):
  assert b,name
  checks.append(name)
 p.w(chunk1+24+16,'i',1234)
 p.invoke(0x2e310b0,0,0x10001)
 check('second chunk existing serial',p.reg('RAX')==1234)
 check('existing serial leaves allocator counter untouched',p.r(p.rip_target(0x2e310ef),'i')==2000)
 p.invoke(0x2e310b0,0,0x10002)
 check('new serial allocated atomically',p.reg('RAX')==2001 and p.r(chunk1+48+16,'i')==2001)
 p.invoke(0x2e310b0,0,0x10002)
 check('repeat returns same serial',p.reg('RAX')==2001)
 # This native function requires a valid index; no out-of-range invocation.
 report={'scope':'Unicorn; synthetic UObject table; no real GC concurrency','exe_sha256':EXPECTED_SHA,
 'passed':len(checks),'checks':checks,'instructions':p.instructions,
 'globals':{'chunks':hex(p.rip_target(0x2e310cb)-pe.base),'count':hex(p.rip_target(0x2e310b6)-pe.base),'serial_counter':hex(p.rip_target(0x2e310ef)-pe.base)},
 'sources':{f:sha(ROOT/f) for f in ['tools/replay_weak.py','tools/replay_pipeline.py']}}
 (ROOT/'reports/weak_replay.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':len(checks),'instructions':p.instructions}))
if __name__=='__main__':main()
