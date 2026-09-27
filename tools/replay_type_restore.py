"""Verify original Tick requests inverse type sync after session restoration."""
import json
from audit_static import PE,GAME,ROOT,sha
from replay_pipeline import Pipeline,EXPECTED_SHA
def run(pe,restore_ack):
 p=Pipeline(pe);requests=[]
 c=p.components[0]
 p.boundary(0x2e1cb40,'fixture_reflected_function_resolver',lambda:p.ret(p.alloc(16)))
 def rpc():
  requests.append(p.r(p.reg('R8'),'B'));p.ret()
 p.w(p.r(c,'Q')+0x268,'Q',p.stub('fixture_reflected_rpc_sink',rpc))
 p.w(c+0x120,'BB',2,2 if restore_ack else 1)
 p.w(c+0x124,'f',-0.1)
 p.frame(full_tick=True)
 return requests,p.instructions
def main():
 pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe');assert sha(pe.path)==EXPECTED_SHA
 corrected,inst=run(pe,False);old,inst2=run(pe,True)
 assert corrected==[2] and old==[]
 report={'scope':'Original Tick control flow with synthetic reflected RPC resolver/sink; no network execution',
 'passed':2,'checks':['preserved native acknowledgement requests restoration type=2','overwritten old acknowledgement wrongly suppresses inverse sync'],
 'corrected_requests':corrected,'faulty_requests':old,'instructions':inst+inst2,
 'sources':{f:sha(ROOT/f) for f in ['tools/replay_type_restore.py','tools/replay_pipeline.py','src/native_adapter.cpp']}}
 (ROOT/'reports/type_restore_replay.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':2,'instructions':inst+inst2}))
if __name__=='__main__':main()
