"""Compare unmodified Haze viewport ingress with a component adapter, offline."""
import hashlib, json, math
from datetime import datetime, timezone
from replay_pipeline import *
from capstone import Cs,CS_ARCH_X86,CS_MODE_64

def main():
    exe=GAME/'Split/Binaries/Win64/SplitFiction.exe'
    digest=sha(exe)
    if digest!=EXPECTED_SHA:raise RuntimeError('Build mismatch: rederive addresses')
    pe=PE(exe);checks=[];cases=[];native=collections.Counter();bounds=collections.Counter()
    total_instructions=0
    def check(name,actual,expected):
        passed=actual==expected
        checks.append({'name':name,'passed':passed,'actual':actual,'expected':expected})
        if not passed:raise AssertionError(checks[-1])
    def collect(p):
        nonlocal total_instructions
        total_instructions+=p.instructions;native.update(p.visited);bounds.update(p.boundaries)
    def ref_balance(p):
        refs=0
        for c in p.components:
            m=c+0x238;e=p.r(m,'Q');bitbase=p.r(m+0x20,'Q') or m+0x10
            for i in range(p.r(m+8,'i')):
                if p.r(bitbase+(i//32)*4,'I')&(1<<(i%32)) and p.r(e+i*0x28+0x10,'Q')==p.ref:refs+=1
        return [p.r(p.ref+8,'i'),10000+refs]
    def setup(p,name,role):
        if name in ['modifier','modifier_release_first']:
            for b in p.binding_arrays[role]:p.w(b+8,'B',2)
        if name=='remote_control':p.control[role]=2
        if name=='type_reset_guard':p.w(p.identities[role]+0x32,'B',1)
        if name=='axis_scale':
            p.w(p.axes[role]+0x2c,'f',2.0);p.w(p.axes[role]+0x34,'B',1)
        if name=='forced_keyboard':
            # Synthetic identity mode 2 uses the native zero-device predicate.
            p.w(p.identities[role]+0x31,'B',2)
    def event(key=KEY,ev=0,delta=None,samples=1):return ('send',key,ev,delta,samples)
    FRAME=('frame',);RESET=('reset',)
    seqs={
        'press_hold_release':[event(),FRAME,FRAME,event(ev=1),FRAME,FRAME],
        'repeat':[event(),FRAME,event(ev=2),FRAME,event(ev=1),FRAME],
        'same_frame_tap':[event(),event(ev=1),FRAME,FRAME],
        'frame_separated_tap':[event(),FRAME,event(ev=1),FRAME],
        'multi_binding':[event(),FRAME,event(OTHER_KEY),FRAME,event(ev=1),FRAME,event(OTHER_KEY,1),FRAME],
        'modifier':[event(),FRAME,event(ev=1),event(CTRL),event(),FRAME,event(ev=1),event(CTRL,1),FRAME],
        'modifier_release_first':[event(CTRL),event(),FRAME,event(CTRL,1),event(ev=1),FRAME],
        'keyboard_axis':[event(MOVE),FRAME,FRAME,event(MOVE,1),FRAME,FRAME],
        'mouse':[event(MOUSE_X,delta=3.5,samples=2),event(MOUSE_Y,delta=-4.0,samples=3),FRAME,FRAME],
        'mouse_zero_samples':[event(MOUSE_X,delta=0.0,samples=2),FRAME,FRAME],
        'mouse_zero_count':[event(MOUSE_X,delta=3.0,samples=0),FRAME,FRAME],
        'mouse_accumulate':[event(MOUSE_X,delta=3.5,samples=2),event(MOUSE_X,delta=-1.5,samples=3),FRAME,FRAME],
        'axis_scale':[event(MOUSE_X,delta=3.0,samples=1),FRAME,FRAME],
        'reset_held':[event(CTRL),event(),event(MOVE),event(MOUSE_X,delta=5.0),FRAME,RESET,FRAME,FRAME],
        'unknown_action':[event(CTRL),FRAME,event(CTRL,1),FRAME],
        'remote_control':[event(),event(MOUSE_X,delta=3.0),FRAME,event(ev=1),FRAME],
        'type_reset_guard':[event(),FRAME,FRAME],
        'forced_keyboard':[event(),FRAME,event(ev=1),FRAME],
    }
    last_p=None
    try:
        for role in [0,1]:
            for name,seq in seqs.items():
                runs={};objects={}
                for mode in ['R','D']:
                    p=Pipeline(pe,keyboard_role=role);last_p=p;setup(p,name,role)
                    snapshots=[];results=[]
                    for op in seq:
                        if op[0]=='send':results.append(p.send(mode,role,key=op[1],event=op[2],delta=op[3],samples=op[4]))
                        elif op[0]=='frame':p.frame(full_tick=True)
                        elif op[0]=='reset':p.invoke(0xb17cf00,p.components[role])
                        snapshots.append(p.state())
                    runs[mode]={'snapshots':snapshots,'handled':results}
                    check(f'{role}/{name}/{mode}/FKey_balance',*ref_balance(p))
                    objects[mode]=p
                check(f'{role}/{name}/viewport_vs_adapter',runs['D'],runs['R'])
                # Strong countercheck: the reference must actually execute routing
                # and ingress; equality with two bypassed paths would be meaningless.
                check(f'{role}/{name}/reference_routes_native',objects['R'].visited[0xb19de80]>0 and objects['R'].visited[0xb1a1e70]>0,True)
                cases.append({'name':name,'keyboard_role':role,'dt':1/60,'passed':True,'events':seq,'reference':runs['R']})
                for p in objects.values():collect(p)
        # Variable timing uses the same event stream on fresh fixtures.
        timing={}
        for mode in ['R','D']:
            p=Pipeline(pe);last_p=p;rows=[]
            for dt,ev in [(1/30,0),(1/144,None),(1/60,1),(1/120,None)]:
                if ev is not None:p.send(mode,0,event=ev)
                p.send(mode,0,MOUSE_X,delta=2.0,samples=2)
                rows.append(p.frame(dt=dt,full_tick=True))
            timing[mode]=rows;collect(p)
        check('variable_dt_reference_match',timing['D'],timing['R'])

        # Independent expected values and failure-detection experiments.
        p=Pipeline(pe);last_p=p
        p.send('D',0);s=p.frame(full_tick=True)
        check('press_published_bits',s[0]['action'][:3],[1,1,0])
        check('press_non_target_untouched',s[1]['action'][:3],[0,0,0])
        s=p.frame(full_tick=True);check('hold_history',s[0]['action'][:3],[1,1,1])
        p.send('D',0,event=1);s=p.frame(full_tick=True)
        check('release_published_bits',s[0]['action'][:3],[0,0,1])
        check('release_timestamp_advances',s[0]['action'][4]>s[0]['action'][3],True)
        collect(p)
        p=Pipeline(pe);last_p=p;p.send('D',0);p.send('D',0,event=1);s=p.frame(full_tick=True)
        check('same_frame_tap_collapses',s[0]['action'][:3],[0,0,0]);collect(p)
        p=Pipeline(pe);last_p=p;p.send('D',0);s=p.frame(full_tick=True);p.send('D',0,event=1);s2=p.frame(full_tick=True)
        check('separate_frames_preserve_tap',[s[0]['action'][:3],s2[0]['action'][:3]],[[1,1,0],[0,0,1]]);collect(p)

        # Real hash collision, duplicate replacement/free-list reuse, and independent players.
        p=Pipeline(pe);last_p=p
        check('fixture_has_real_hash_collision',p.hash(KEY)&15,p.hash(OTHER_KEY)&15)
        p.send('D',0,OTHER_KEY);p.send('D',0,KEY);p.send('D',1,KEY);p.frame(full_tick=True)
        p.send('D',0,KEY,event=1);s=p.frame(full_tick=True)
        check('P1_release_keeps_P2_pressed',[x['action'][1] for x in s],[0,1])
        p.send('D',1,KEY,event=1);p.frame(full_tick=True)
        for i in range(20):
            p.send('D',1,KEY,event=i%2);p.frame(full_tick=True)
        m=p.components[1]+0x238
        check('bookkeeping_dedup_count',p.r(m+8,'i')-p.r(m+0x34,'i'),1)
        check('real_dedup_helper_executed',p.visited[0x30bce80]>0,True)
        check('real_free_list_branch_executed',p.visited[0x2a92212]>0,True)
        check('dedup_ref_balance',*ref_balance(p));collect(p)

        p=Pipeline(pe);last_p=p
        for role in [0,1]:
            for b in p.binding_arrays[role]:p.w(b+8,'B',2)
        p.send('D',0,CTRL);p.send('D',0,KEY);p.send('D',1,KEY);s=p.frame(full_tick=True)
        check('modifier_player_isolation',[x['action'][1] for x in s],[1,0]);collect(p)

        p=Pipeline(pe);last_p=p
        p.send('D',0,MOUSE_X,delta=3.5,samples=2);p.send('D',1,MOUSE_X,delta=-7.0,samples=3)
        before=p.state()
        check('independent_axis_accumulation',[x['axis_raw'][0] for x in before],[[3.5,2],[-7.0,3]])
        s=p.frame(full_tick=True)
        check('independent_axis_publication',[x['axis'][0][0] for x in s],[3.5,-7.0])
        check('axis_consumes_accumulators',[x['axis_raw'][0] for x in s],[[0.0,0],[0.0,0]])
        check('scalar_to_vector_native_publication',[x['vectors'][0] for x in s],[[3.5,0.0],[-7.0,0.0]])
        s=p.frame(full_tick=True);check('neutral_mouse_frame',[x['axis'][0][0] for x in s],[0.0,0.0]);collect(p)

        # Negative controls: removing required work must produce a detected mismatch.
        negative={}
        p=Pipeline(pe);last_p=p;p.send('R',0);ref=p.frame(full_tick=True);collect(p)
        p=Pipeline(pe);last_p=p;p.send('D',0,raw=True);bare=p.frame(full_tick=True);collect(p)
        check('detect_missing_type_adapter',bare!=ref,True)
        negative['missing_type']={'reference':ref[0]['type'],'bare_direct':bare[0]['type']}
        p=Pipeline(pe);last_p=p;p.send('D',0);p.frame(full_tick=True);no_release=p.frame(full_tick=True);collect(p)
        check('detect_missing_release',no_release[0]['action'][1]!=0,True)
        negative['missing_release']={'published':no_release[0]['action'][:3]}
        p=Pipeline(pe);last_p=p;p.send('D',1);s=p.frame(full_tick=True);collect(p)
        check('detect_wrong_player_target',s[0]['action'][1]==0 and s[1]['action'][1]==1,True)
        negative['wrong_target']={'players':[x['action'][:3] for x in s]}
        samples=[]
        for n in [2,0]:
            p=Pipeline(pe);last_p=p;p.send('D',0,MOUSE_X,delta=3.0,samples=n);samples.append(p.state()[0]['axis_raw'][0]);collect(p)
        check('detect_dropped_sample_count',samples[0]!=samples[1],True);negative['samples']=samples

        # Reset timing: invoking the native reset does not itself publish release.
        p=Pipeline(pe);last_p=p;p.send('D',0,CTRL);p.send('D',0,KEY);p.send('D',0,MOVE);p.frame(full_tick=True)
        p.invoke(0xb17cf00,p.components[0]);at_reset=p.state()[0]
        check('reset_clears_current_but_not_published',at_reset['action'][:2],[0,1])
        after=p.frame(full_tick=True)[0]
        check('next_tick_completes_release',after['action'][:3],[0,0,1])
        check('reset_clears_modifiers',after['modifiers'],[0]*8)
        check('reset_clears_keyboard_axis',after['axis'][2][0],0.0)
        check('reset_FKey_balance',*ref_balance(p))
        negative['reset_timing']={'at_return':at_reset,'after_tick':after};collect(p)

        # The direct candidate is gameplay-scoped: UI and missing identity need an outer gate.
        boundary_examples={}
        for label,configure in [('console_consumes',lambda p:p.enable_console()),
                                ('no_lobby_member',lambda p:p.w(p.lobby+0x48,'i',0))]:
            observed={}
            for mode in ['R','D']:
                p=Pipeline(pe);last_p=p;configure(p);p.send(mode,0)
                observed[mode]=p.frame(full_tick=True)[0];collect(p)
            check('detect_required_outer_gate/'+label,
                  observed['R']['action'][1]==0 and observed['D']['action'][1]==1,True)
            boundary_examples[label]=observed
        # Keep an existing published action, then ask the native identity to reset.
        p=Pipeline(pe);last_p=p;p.send('D',0);p.frame(full_tick=True)
        p.w(p.identities[0]+0x32,'B',1);during=p.frame(full_tick=True)[0]
        p.w(p.identities[0]+0x32,'B',0);after=p.frame(full_tick=True)[0]
        check('identity_reset_tick_defers_release',during['action'][:2],[0,1])
        check('identity_reset_following_tick_publishes',after['action'][:2],[0,0])
        boundary_examples['identity_reset_timing']={'during':during,'following':after};collect(p)
        # Grow a real pending-key container and its hash, with only allocator calls stubbed.
        p=Pipeline(pe);last_p=p
        for j in range(70):
            n=2000+j;p.details[n]=p.details[KEY];p.send('D',0,n)
        m=p.components[0]+0x238
        check('native_key_container_growth_count',p.r(m+8,'i')-p.r(m+0x34,'i'),70)
        check('native_key_container_capacity_grew',p.r(m+12,'i')>=70,True)
        check('native_key_container_hash_grew',p.r(m+0x48,'i')>16,True)
        for j in range(70):p.send('D',0,2000+j,event=1)
        check('native_growth_FKey_balance',*ref_balance(p))
        collect(p)

        # Check observable native consumer helpers, not inferred meaning of byte fields.
        p=Pipeline(pe);last_p=p
        p.send('D',0);s=p.frame(full_tick=True)[0]
        check('native_consumers_press',s['native_poll'],{'held':True,'started':True,'stopped':False,'vector':[0.0,0.0]})
        s=p.frame(full_tick=True)[0]
        check('native_consumers_hold',s['native_poll'],{'held':True,'started':False,'stopped':False,'vector':[0.0,0.0]})
        p.send('D',0,event=1);s=p.frame(full_tick=True)[0]
        check('native_consumers_release',s['native_poll'],{'held':False,'started':False,'stopped':True,'vector':[0.0,0.0]})
        s=p.frame(full_tick=True)[0]
        check('native_consumers_neutral',s['native_poll'],{'held':False,'started':False,'stopped':False,'vector':[0.0,0.0]})
        p.send('D',0,MOUSE_X,delta=3.0,samples=2);p.send('D',0,MOUSE_Y,delta=-4.0,samples=2)
        s=p.frame(full_tick=True)[0]
        check('native_vector_consumer_reads_output',s['native_poll']['vector'],[3.0,-4.0]);collect(p)
        # The reset effect depends on phase: held clears immediately, while history
        # and timestamps still settle on subsequent input ticks.
        p=Pipeline(pe);last_p=p;p.send('D',0);p.frame(full_tick=True)
        p.invoke(0xb17cf00,p.components[0]);now=p.state()[0]
        check('reset_native_held_immediately_false',now['native_poll']['held'],False)
        check('reset_before_history_update_no_stopped_edge',now['native_poll']['stopped'],False)
        next_frame=p.frame(full_tick=True)[0]
        check('reset_next_frame_native_stopped_edge',next_frame['native_poll']['stopped'],True);collect(p)
    except Exception as exc:
        report={'passed':False,'error':str(exc),'checks':checks,'completed_cases':cases}
        if last_p:report['debug']={'rip':hex(last_p.reg('RIP')-pe.base),'recent':list(last_p.recent),'boundaries':last_p.boundaries}
        (ROOT/'reports/pipeline_failure.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'error':str(exc),'completed_cases':len(cases),'debug':report.get('debug')},indent=2));raise

    required={0x30ba3e0:'pending key insert',0x2a921f0:'sparse allocation',
              0x30bce80:'dedup replacement',0x2bc1de0:'dirty action insertion',
              0xb180d50:'action publication',0xb17ef90:'axis publication',
              0xb17fb50:'vector synthesis',0xb17fd30:'scalar to vector',
              0xb17ff00:'raw axis vector',0xb17cf00:'native reset',
              0xb17e070:'input Tick',0xb291010:'viewport key',0xb290c30:'viewport axis',
              0xb19de80:'real identity lookup',0xb1a1e70:'real device predicate',0xb19ddf0:'real player lookup',
              0xcb85300:'native cookie normal-path check',0x6f001a0:'IsActioning native helper',0x6f00270:'WasActionStarted native helper',0x6f00340:'WasActionStopped native helper',0x6f00730:'GetAttributeVector2D native helper'}
    for r,n in required.items():check('native_coverage/'+n,native[r]>0,True)
    report={'created_utc':datetime.now(timezone.utc).isoformat(),'exe_sha256':digest,
        'scope':'offline Unicorn: synthetic valid object graph; unmodified Haze viewport vs component adapter through input Tick state/vector publication',
        'passed':all(x['passed'] for x in checks),'check_count':len(checks),'paired_case_count':len(cases)+1,
        'instructions_executed':total_instructions,'native_coverage':{hex(r):{'name':n,'entry_count':native[r]} for r,n in required.items()},
        'boundaries':dict(bounds),'checks':checks,'cases':cases,'variable_dt':timing,'negative_controls':negative,'required_outer_gate_examples':boundary_examples,
        'source_sha256':{n:sha(ROOT/'tools'/n) for n in ['replay_pipeline.py','compare_pipeline.py','replay_native.py','audit_static.py']},
        'verified_boundary':'native action/vector polling helpers plus component action/current/previous/timestamps, scalar/raw/vector maps after native Tick',
        'limitations':['Synthetic FName, FKeyDetails, settings, class flags, key/action bindings and two already valid identities; no live identity allocation established.',
            'World/GI access and actor control/time scale are environment boundaries. Actual identity/device predicate and player lookup execute natively.',
            'UE base input dispatch is a declared sink; platform event capture, controller routing, Slate/global shortcut behavior not verified.',
            'Component type RPC is deferred by fixture timer. Actual network/reflection synchronization is not verified.',
            'Native polling helpers execute on synthetic context records; full gameplay capabilities, script VM invocation, retail asset mappings, physical device handling and menus are not verified.',
            'Smoothing disabled and no custom response curves/deadzone pairs; no claim for all settings or all input devices.',
            'Allocation is a bounded synthetic arena; OS allocator, OOM, last-reference destructors and Windows exception unwinding not verified.',
            'No private clone is generated or tested; this compares unmodified original viewport with the candidate direct adapter.'],
        'game_launched':False,'live_process_access':False,'production_adapter_ready':False}
    (ROOT/'reports/pipeline_comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    # Store the exact disassembly used for reviewed whole native publication functions.
    md=Cs(CS_ARCH_X86,CS_MODE_64)
    for name,a,b in [('action_frame',0xb180d50,0xb1810c1),('axis_frame',0xb17ef90,0xb17fb49),
                      ('vector_frame',0xb17fb50,0xb17fd0b),('component_reset',0xb17cf00,0xb17d680),('consumer_held',0x6f001a0,0x6f00263),('consumer_started',0x6f00270,0x6f0033b),('consumer_stopped',0x6f00340,0x6f0040b),('consumer_vector',0x6f00730,0x6f00772)]:
        lines=[f'{i.address-pe.base:08x} {i.mnemonic} {i.op_str}' for i in md.disasm(pe.read(a,b-a),pe.base+a)]
        (ROOT/'reports/disasm'/f'{name}.txt').write_text('\n'.join(lines)+'\n')
    print(json.dumps({k:report[k] for k in ['passed','check_count','paired_case_count','instructions_executed','boundaries']},indent=2))
if __name__=='__main__':main()
