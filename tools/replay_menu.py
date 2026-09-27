"""Run original menu/identity instructions with explicit object/RPC boundaries."""
import json
from audit_static import PE,GAME,ROOT,sha
from replay_pipeline import Pipeline,EXPECTED_SHA
def main():
 pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');assert sha(pe.path)==EXPECTED_SHA
 p=Pipeline(pe);checks=[]
 def check(name,b):assert b,name;checks.append(name)
 # Real DevTCP identity lookup, including original predicate and native array
 # append. UObject construction is an explicit boundary, not emulated login.
 online=p.alloc(0x300);ids=p.alloc(64);made=[]
 p.w(online+0x20,'Q',p.gi);p.w(online+0xe0,'Qii',ids,0,8)
 def new_identity():
  a=p.alloc(0x100);p.w(a,'Q',pe.base+0xe6803d0);made.append(a);p.ret(a)
 p.boundary(0xb1a2880,'UObject_identity_constructor_fixture',new_identity)
 p.invoke(0xb1f2fe0,online,0);first=p.reg('RAX')
 check('keyboard identity active with keyboard-only mode',p.r(first+0x30,'H')==0x201)
 p.invoke(0xb1f2fe0,online,1);second=p.reg('RAX')
 check('device 1 creates a distinct active identity without hardware API',second!=first and p.r(second+0x30,'H')==0x101 and p.r(second+0x34,'i')==1)
 p.invoke(0xb1f2fe0,online,1)
 check('repeated identity request reuses existing identity',p.reg('RAX')==second and len(made)==2 and p.r(online+0xe8,'i')==2)
 p.invoke(0xb1a2450,second);check('base identity engagement reports Engaged=0',p.reg('RAX')==0)
 # Original menu Join: rooted world and profile data boundaries, actual member insert.
 profile=p.alloc(0x600);pdata=p.alloc(0x300);p.w(pdata,'B',1)
 p.w(p.gi+0x2a0,'Q',profile);p.w(p.lobby+0x50,'BB',0,0)
 p.w(p.lobby+0x38,'Q',first);members=p.r(p.lobby+0x40,'Q')
 p.w(members,'QBB',first,2,0);p.w(members+16,'QBB',0,2,0)
 p.boundary(0xb1fa0e0,'loaded_profile_fixture',lambda:p.ret(pdata))
 # The actual local creation entry is 0xb19f020 (not adjacent host
 # creation 0xb19f0f0). Run its initialization and verify untouched empty
 # member slots, with chapter defaults/profile/UObject allocation as boundaries.
 default_class=p.alloc(0x200);default_object=p.alloc(0x200)
 p.w(default_class+0x170,'Q',default_object);p.w(default_object+0x130,'i',0)
 p.boundary(0x6f05d60,'chapter_defaults_fixture',lambda:p.ret(default_class))
 p.boundary(0x6f07a40,'progress_point_assignment_fixture',lambda:p.ret(0))
 p.boundary(0x2a68600,'empty_string_assignment_fixture',lambda:p.ret(0))
 p.boundary(0xb106c50,'lobby_object_allocation_fixture',lambda:p.ret(p.lobby))
 p.w(p.gi+0x330,'Q',0)
 p.invoke(0xb19f020,p.viewport,first)
 check('original local creation publishes the lobby',p.r(p.gi+0x330,'Q')==p.lobby)
 check('original local creation sets owner but leaves both seats empty',
       p.r(p.lobby+0x38,'Q')==first and p.r(members,'Q')==0 and p.r(members+16,'Q')==0)
 check('original local lobby uses two unselected unready slots',
       p.r(p.lobby+0x48,'i')==2 and p.r(p.lobby+0x51,'B')==0 and
       p.r(members+8,'H')==2 and p.r(members+24,'H')==2)
 p.invoke(0xb19f590,p.viewport,first)
 check('original add-member API seats existing owner first',
       p.r(members,'Q')==first and p.r(members+16,'Q')==0 and p.r(p.lobby+0x38,'Q')==first)
 p.invoke(0xb19f590,p.viewport,second)
 check('native join fills empty slot',p.r(members+16,'Q')==second)
 check('native join preserves existing owner',p.r(members,'Q')==first)
 # A menu owner may remain unseated while different local identities occupy
 # the two slots; the real add-member API does not require owner membership.
 p.w(members,'Q',second);p.w(members+16,'Q',0)
 third=p.alloc(0x100)
 p.w(third,'Q',pe.base+0xe6803d0);p.w(third+0x30,'BB',1,1)
 p.invoke(0xb19f590,p.viewport,third)
 check('original add-member preserves a seated non-owner and an unseated menu owner',
       p.r(members,'Q')==second and p.r(members+16,'Q')==third and p.r(p.lobby+0x38,'Q')==first)
 p.w(members,'Q',first);p.w(members+16,'Q',second)
 p.invoke(0xb19f590,p.viewport,second)
 check('duplicate native join does not append',p.r(p.lobby+0x48,'i')==2)
 p.w(members+16,'Q',0);p.w(pdata,'B',0);p.invoke(0xb19f590,p.viewport,second)
 check('native join refuses unloaded profile',p.r(members+16,'Q')==0)
 p.w(pdata,'B',1);p.w(p.lobby+0x50,'B',4);p.invoke(0xb19f590,p.viewport,second)
 check('native join refuses gameplay state',p.r(members+16,'Q')==0)
 p.w(p.lobby+0x50,'B',3);p.w(members+16,'Q',second)
 # Native leaf helpers used by the reflected local lobby RPCs.
 p.invoke(0xb19e3e0,p.lobby,first,0);p.invoke(0xb19e3e0,p.lobby,second,1)
 p.invoke(0xb19e420,p.lobby,first,1);p.invoke(0xb19e420,p.lobby,second,1)
 check('original member selection/ready fields',p.r(members+8,'H')==0x100 and p.r(members+24,'H')==0x101)
 # Validate the exact public select/ready wrapper ABI to the reflection boundary.
 klass=p.alloc(0x200);cdo=p.alloc(0x100);vt=p.alloc(0x300);p.w(klass+0x170,'Q',cdo);p.w(cdo,'Q',vt)
 calls=[]
 def rpc():
  at=p.reg('R8');calls.append((p.r(at,'Q'),p.r(at+8,'Q'),p.r(at+16,'B')));p.ret(0)
 p.w(vt+0x268,'Q',p.stub('reflection_RPC_sink',rpc))
 p.boundary(0x6f89210,'lobby_statics_CDO_fixture',lambda:p.ret(klass))
 p.boundary(0x2e1cb40,'FName_to_reflected_function_fixture',lambda:p.ret(1))
 p.w(pe.base+0xf9aba60,'Q',0);p.w(pe.base+0xf9aba80,'Q',0)
 p.invoke(0xb19f740,p.viewport,second,1)
 check('public select wrapper passes context identity role',calls[-1]==(p.viewport,second,1))
 p.invoke(0xb19f860,p.viewport,second,1)
 check('public ready wrapper passes context identity ready',calls[-1]==(p.viewport,second,1))
 # Signed-in and prompt wrappers must use +300/+308, not adjacent APIs.
 ovt=p.alloc(0x600);p.w(online,'Q',ovt);p.w(p.gi+0x340,'Q',online)
 login=[]
 def signed_query():login.append(('query',p.reg('RDX')));p.ret(1)
 def sign_prompt():
  d=p.reg('R9');login.append(('prompt',p.reg('RDX'),p.reg('R8'),p.r(d,'i'),p.r(d+8,'Q')));p.ret(0)
 p.w(ovt+0x300,'Q',p.stub('signed_in_query_sink',signed_query))
 p.w(ovt+0x308,'Q',p.stub('sign_in_prompt_sink',sign_prompt))
 p.invoke(0xb1e5d80,p.viewport,second)
 check('signed-in wrapper retains identity and uses correct virtual',login[-1]==('query',second) and p.reg('RAX')==1)
 delegate=p.alloc(16);p.w(delegate,'iiQ',-1,0,0)
 p.invoke(0xb1e5f00,p.viewport,second,0,delegate)
 check('sign-in wrapper uses secondary flag and empty weak delegate',login[-1]==('prompt',second,0,-1,0))
 report={'scope':'original native identity lookup and lobby mutation instructions in Unicorn; synthetic UObject constructor, world/profile access; DevTCP provider only, retail provider unconfirmed; reflected RPC and real sign-in/profile not run',
 'exe_sha256':EXPECTED_SHA,'passed':len(checks),'checks':checks,'instructions':p.instructions,
 'boundaries':dict(p.boundaries),'sources':{f:sha(ROOT/f) for f in ['tools/replay_menu.py','tools/replay_pipeline.py','src/menu_native.hpp','src/menu_workflow.hpp']}}
 (ROOT/'reports/menu_replay.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':len(checks),'instructions':p.instructions}))
if __name__=='__main__':main()
