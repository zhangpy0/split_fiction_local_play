"""Validate the study artifacts and recheck input hashes; no live game access."""
import ast, hashlib, importlib.metadata, json, re, sys
from pathlib import Path
from datetime import datetime, timezone
from audit_static import ROOT, GAME, sha

def main():
    checks=[]
    def check(name,condition,details=None):
        checks.append({'name':name,'passed':bool(condition),'details':details})
    inventory=json.loads((ROOT/'reports/binary_inventory.json').read_text(encoding='utf8'))
    sources=json.loads((ROOT/'reports/source_evidence.json').read_text(encoding='utf8'))
    for relative,meta in inventory['artifacts'].items():
        p=GAME/relative
        actual=sha(p) if p.is_file() else None
        check('artifact unchanged: '+relative,actual==meta['sha256'],actual)
    for name,meta in sources['manifest'].items():
        p=Path(name);actual=sha(p) if p.is_file() else None
        check('source unchanged: '+name,actual==meta['sha256'])
    for p in sorted((ROOT/'reports').glob('*.json')):
        if p.name=='verification.json':continue
        try:json.loads(p.read_text(encoding='utf8'));valid=True
        except Exception as e:valid=False
        check('valid JSON: '+p.name,valid)
    for p in sorted((ROOT/'tools').glob('*.py')):
        try:ast.parse(p.read_text(encoding='utf8'));valid=True
        except SyntaxError:valid=False
        check('Python syntax: '+p.name,valid)
    profiles=json.loads((ROOT/'reports/native_profiles.json').read_text())
    replay=json.loads((ROOT/'reports/native_replay.json').read_text())
    expected=inventory['artifacts']['Split/Binaries/Win64/SplitFiction.exe']['sha256']
    check('profile/replay build match',profiles['exe_sha256']==replay['exe_sha256']==expected)
    for name,size,count in [('viewport_key',1599,3),('viewport_axis',982,6)]:
        p=profiles['profiles'][name]
        check(name+' decoded bounds',p['bytes']==p['decoded_bytes']==size)
        check(name+' unwind fragments',len(p['unwind'])==count)
        check(name+' handler-bearing root',p['unwind'][0]['flags']==3 and p['unwind'][0]['handler_rva']=='0xcb860c8')
    check('corrected online identity RVA',profiles['profiles']['online_identity']['rva']=='0xb1e5ba0')
    check('native replay all checks pass',replay['passed'] and replay['check_count']==57 and len(replay['checks'])==57 and all(c['passed'] for c in replay['checks']))
    check('replay limitations explicit',len(replay['limitations'])>=4 and len(replay['stubs']['0x30ba3e0']['calls'])==16)
    pipeline=json.loads((ROOT/'reports/pipeline_comparison.json').read_text(encoding='utf8'))
    check('pipeline exact build match',pipeline['exe_sha256']==expected)
    check('pipeline all 210 checks pass',pipeline['passed'] and pipeline['check_count']==210 and len(pipeline['checks'])==210 and all(x['passed'] for x in pipeline['checks']))
    check('pipeline 37 paired scenarios',pipeline['paired_case_count']==37 and len(pipeline['cases'])==36 and pipeline['variable_dt']['R']==pipeline['variable_dt']['D'])
    check('pipeline paired snapshots match expected status',all(x['passed'] for x in pipeline['cases']))
    check('pipeline boundaries and no live claims',len(pipeline['limitations'])>=8 and not pipeline['game_launched'] and not pipeline['live_process_access'] and not pipeline['production_adapter_ready'])
    for filename,expected_sha in pipeline['source_sha256'].items():
        check('pipeline source hash: '+filename,sha(ROOT/'tools'/filename)==expected_sha)
    for rva in ['0x30ba3e0','0x30bce80','0xb17e070','0xb17cf00','0x6f001a0','0x6f00270','0x6f00340','0x6f00730']:
        check('pipeline executed native entry: '+rva,pipeline['native_coverage'][rva]['entry_count']>0)
    for report_name in ['key_replay.json','schedule_replay.json','weak_replay.json','host_profile_replay.json','type_restore_replay.json','controller_checks.json','menu_replay.json','wizard_checks.json']:
        r=json.loads((ROOT/'reports'/report_name).read_text())
        check(report_name+' checks passed',r['passed']==len(r['checks']) and r['passed']>0)
        for file,digest in r['sources'].items():
            check(report_name+' source: '+file,sha(ROOT/file)==digest)
    build=json.loads((ROOT/'reports/native_build.json').read_text())
    expected_suites={'core':44,'adapter':36,'registry':12,'dll':12,'gate':14,'topology':21,'host':14,'capture':66,'exports':10,'integration':116,'observe_detach':15,'menu':55,'menu_pump':22,'native_menu':28,'identification':24}
    check('C++ suites passed',all(build[name]['passed']==count for name,count in expected_suites.items()))
    for file,digest in build['sources'].items():
        check('native build source: '+file,sha(ROOT/file)==digest)
    for file,meta in build['artifacts'].items():
        check('native artifact hash: '+file,sha(ROOT/'build'/file)==meta['sha256'])
    gui=json.loads((ROOT/'reports/gui_build.json').read_text(encoding='utf8'))
    check('GUI offline checks passed',gui['passed']==len(gui['checks']) and gui['passed']>0)
    check('GUI standalone requires no Python',gui['portable_no_python']['passed'] and not gui['portable_no_python']['game_access'])
    check('GUI did not rebuild tested native binaries',not gui['native_rebuilt'])
    for name,digest in gui['sources'].items():
        check('GUI source: '+name,sha(ROOT/name)==digest)
    for name,meta in gui['artifacts'].items():
        check('GUI artifact: '+name,sha(ROOT/name)==meta['sha256'])
    for name,digest in gui['previews'].items():
        check('GUI preview: '+name,sha(ROOT/name)==digest)
    for asset in gui['bundle']['assets']:
        check('GUI embeds user-tested artifact: '+asset['name'],asset['hash']==build['artifacts'][asset['name']]['sha256'])
    live=json.loads((ROOT/'reports/live_test_20260927_180736.json').read_text(encoding='utf8'))
    for name,digest in live['sources'].items():
        check('user live-test input unchanged: '+name,sha(ROOT/name)==digest)
    check('live result scope retained',live['user_summary']=={'通过':6,'失败':1,'未测':1} and not live['gui_live_tested'] and not live['device_unplug_live_tested'])
    gui_live=json.loads((ROOT/'reports/gui_live_20260927_202739.json').read_text(encoding='utf8'))
    for name,digest in gui_live['sources'].items():
        check('GUI live log unchanged: '+name,sha(ROOT/name)==digest)
    check('GUI live control flow confirmed',gui_live['gui_flow_runtime_verified'] and
          len(gui_live['outcomes'])==7 and all(x['outcome']=='success' for x in gui_live['outcomes']) and
          gui_live['final_status']['state']==5 and not gui_live['controller_failures'])
    check('GUI live evidence limits retained',not gui_live['human_gameplay_results_present'] and
          not gui_live['exact_gui_build_identifiable'] and len(gui_live['foreground_errors'])==1)
    adapter_profile=json.loads((ROOT/'reports/adapter_profile.json').read_text())
    check('adapter exact build',adapter_profile['exe_sha256']==expected)
    aim=json.loads((ROOT/'reports/aim_patch.json').read_text())
    check('aim patch source unchanged',sha(Path(aim['source']))==aim['source_sha256'])
    check('aim patch output unchanged',sha(ROOT/aim['output'])==aim['output_sha256'])
    check('aim patch diff unchanged',sha(ROOT/'patches/independent_2d_aim/review.diff')==aim['diff_sha256'])
    check('aim patch not misrepresented as compiled/deployed',all(aim['checks'].values()) and not aim['game_deployed'] and not aim['script_compiled'])
    # Validate only real local file links, preserving drive letters and optional line numbers.
    links=[]
    for p in [ROOT/'README.md',*(ROOT/'docs').glob('*.md')]:
        t=p.read_text(encoding='utf8')
        for match in re.finditer(r'\]\((?:<([^>]+)>|([^)\n]+))\)',t):
            dest=(match[1] or match[2]).strip()
            if not re.match(r'^[A-Za-z]:/',dest):continue
            dest=re.sub(r':\d+$','',dest)
            # The verification report is produced below, so its link is resolved prospectively.
            okay=Path(dest).exists() or Path(dest)==ROOT/'reports/verification.json'
            links.append({'document':str(p),'destination':dest,'exists':okay})
        check('balanced code fences: '+p.name,t.count('~~~')%2==0)
    check('all local document links resolve',all(x['exists'] for x in links),{'count':len(links),'missing':[x for x in links if not x['exists']]})
    result={'created_utc':datetime.now(timezone.utc).isoformat(),
            'scope':'on-disk artifact validation and baseline hash comparison only',
            'python':sys.version,'dependencies':{x:importlib.metadata.version(x) for x in ['capstone','unicorn']},
            'passed':all(x['passed'] for x in checks),'check_count':len(checks),'checks':checks,
            'summary':{'input_artifacts_hashed':len(inventory['artifacts']),'source_files_hashed':len(sources['manifest']),
                       'document_links':len(links),'native_replay_assertions':replay['check_count'],'pipeline_assertions':pipeline['check_count'],'paired_scenarios':pipeline['paired_case_count']}}
    (ROOT/'reports/verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:result[k] for k in ['passed','check_count','summary']},indent=2))
    if not result['passed']:
        print(json.dumps([x for x in checks if not x['passed']],ensure_ascii=False,indent=2));sys.exit(1)
if __name__=='__main__':main()
