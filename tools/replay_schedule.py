"""Feed actual C++ queue output to unmodified retail key/axis/Tick/query code."""
import json,struct
from audit_static import PE,GAME,ROOT,sha
from replay_pipeline import Pipeline,KEY,MOUSE_X,MOUSE_Y,EXPECTED_SHA
def main():
 pe=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
 assert sha(pe.path)==EXPECTED_SHA
 path=ROOT/'reports/cpp_schedule.json';schedule=json.loads(path.read_text());p=Pipeline(pe)
 states=[];checks=[]
 for frame in schedule['frames']:
  for role,events in enumerate(frame):
   for event in events:
    name={ord('W'):KEY,261:MOUSE_X,262:MOUSE_Y}[event['token']]
    p.send('D',role,key=name,event=0 if event['down'] else 1,delta=event['delta'] if event['kind']==1 else None,samples=event['samples'])
  states.append(p.frame(full_tick=True))
 def check(name,condition):
  assert condition,name
  checks.append(name)
 check('P1 short tap started',states[0][0]['native_poll']['started'])
 check('P1 short tap released next consumed frame',states[1][0]['native_poll']['stopped'])
 check('P2 held while P1 releases',states[1][1]['native_poll']['held'] and not states[1][1]['native_poll']['started'])
 check('P2 release isolated',states[2][1]['native_poll']['stopped'])
 # P1 motion follows W release in FIFO, so arrives on frame 1.
 check('P1 FIFO mouse delta',states[1][0]['native_poll']['vector']==[7.0,3.0])
 check('P2 independent mouse delta',states[0][1]['native_poll']['vector']==[-4.0,-2.0])
 check('Both return to neutral',all(not s['native_poll']['held'] and s['native_poll']['vector']==[0.0,0.0] for s in states[-1]))
 report={'scope':'Compiled C++ scheduling connected to Unicorn retail ingress + Tick + poll; FNames/objects/settings synthetic',
 'passed':len(checks),'checks':checks,'frames':states,'native_instructions':p.instructions,
 'sources':{str(f.relative_to(ROOT)).replace('\\','/'):sha(f) for f in [path,ROOT/'build/emit_schedule.exe',ROOT/'tests/emit_schedule.cpp',ROOT/'src/input_core.hpp',ROOT/'tools/replay_schedule.py',ROOT/'tools/replay_pipeline.py']}}
 (ROOT/'reports/schedule_replay.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'passed':len(checks),'instructions':p.instructions}))
if __name__=='__main__':main()
