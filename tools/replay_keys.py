"""Unmodified GetKeyFromCodes, Details resolver, assignment and destruction tests."""
import json,struct
from audit_static import PE,GAME,ROOT,sha
from replay_pipeline import Pipeline,KEY,OTHER_KEY,MOUSE_X,EXPECTED_SHA
def main():
 pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');assert sha(pe.path)==EXPECTED_SHA
 p=Pipeline(pe); checks=[]
 def check(name,value):
  assert value,name
  checks.append(name)
 manager=p.alloc(0xa0)
 def codemap(at,rows):
  entries=p.map_init(at,[],0x28,0x20)
  p.w(at+8,'i',len(rows));p.w(at+0x10,'I',(1<<len(rows))-1);p.w(at+0x28,'i',len(rows))
  buckets=p.r(at+0x40,'Q')
  for i,(code,name) in enumerate(rows):
   e=entries+i*0x28;h=code&15
   p.w(e,'I',code);p.w(e+8,'QQQ',name,p.details[name],p.ref)
   p.w(e+0x20,'ii',p.r(buckets+h*4,'i'),h);p.w(buckets+h*4,'i',i)
 codemap(manager,[(0x20,OTHER_KEY),(0xa2,OTHER_KEY),(0x10,OTHER_KEY)])
 codemap(manager+0x50,[(ord('W'),KEY),(ord('A'),OTHER_KEY)])
 p.w(pe.base+0xf966d10,'Q',manager);p.invoke(0x2e914d0)
 check('initialized manager fast path returns live singleton',p.reg('RAX')==manager)
 invalid=p.rip_target(0x2e9229e);p.w(invalid,'QQQ',0,0,0)
 for label,vk,char,expected in [('VK priority',0x20,ord('W'),OTHER_KEY),('character fallback',ord('W'),ord('W'),KEY),('modifier',0xa2,0,OTHER_KEY),('collision traversal',0x20,0,OTHER_KEY),('invalid key',0xfe,0,0)]:
  out=p.alloc(24);before=p.r(p.ref+8,'i');p.invoke(0x2e91fb0,manager,out,vk,char)
  check(label+' name',p.r(out,'Q')==expected)
  check(label+' ownership',p.r(p.ref+8,'i')==before+bool(expected))
  p.invoke(0x2e6a620,out);check(label+' balanced destruction',p.r(p.ref+8,'i')==before)
 # Resolve lazy Details through the real global registry and native map lookup.
 registry=p.rip_target(0x2e8fb0a)
 entries=p.map_init(registry,[KEY],0x30,0x28)
 p.w(entries+0x18,'QQ',p.details[KEY],p.ref)
 lazy=p.alloc(24);p.w(lazy,'Q',KEY);before=p.r(p.ref+8,'i')
 p.invoke(0x2e90e60,lazy)
 check('lazy Details registry lookup',p.r(lazy+8,'Q')==p.details[KEY])
 check('lazy Details owning reference',p.r(p.ref+8,'i')==before+1)
 dest=p.alloc(24);p.invoke(0x2e8fa10,dest,lazy)
 check('zero initialized assignment owns reference',p.r(p.ref+8,'i')==before+2)
 p.invoke(0x2e8fa10,dest,dest)
 check('self assignment reference balanced',p.r(p.ref+8,'i')==before+2)
 p.invoke(0x2e6a620,dest);p.invoke(0x2e6a620,lazy)
 check('lazy Details and copies released',p.r(p.ref+8,'i')==before)
 # Real refcount atomics and virtual destructor dispatch at final strong/weak reference.
 ref=p.alloc(32);vt=p.alloc(16);destroyed=[]
 p.w(ref,'Qii',vt,1,1)
 p.w(vt,'Q',p.stub('fixture_details_final_destroy',lambda:(destroyed.append('strong'),p.ret())))
 p.w(vt+8,'Q',p.stub('fixture_refblock_final_destroy',lambda:(destroyed.append('weak'),p.ret())))
 final=p.alloc(24);p.w(final,'QQQ',KEY,p.details[KEY],ref);p.invoke(0x2e6a620,final)
 check('last strong and weak virtual dispatch',destroyed==['strong','weak'])
 check('last reference counters reach zero',p.r(ref+8,'i')==0 and p.r(ref+12,'i')==0)
 report={'scope':'Unicorn only; synthetic manager and key registry; no dynamic character registration or real key map initialization','exe_sha256':EXPECTED_SHA,'checks':checks,'passed':len(checks),'native_instructions':p.instructions,'boundaries':dict(p.boundaries),'sources':{f:sha(ROOT/f) for f in ['tools/replay_keys.py','tools/replay_pipeline.py','tools/replay_native.py']}}
 (ROOT/'reports/key_replay.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':len(checks),'instructions':p.instructions}))
if __name__=='__main__':main()
