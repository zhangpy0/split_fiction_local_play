"""Record source evidence and source hashes without writing into either game/project."""
import json, re, subprocess
from audit_static import ROOT, GAME, sha
from pathlib import Path
OLD=ROOT.parent/'it_takes_two_local_play'
GAME_SOURCES={
 'Core/Players/PlayerCharacter.as':[(1,16),(130,145)],
 'GUI/MainMenu/Lobby/LobbyPlayersWidget.as':[(239,288),(372,427),(474,489)],
 'GUI/MainMenu/Lobby/LobbyCharacterSelectWidget.as':[(195,260)],
 'GUI/MainMenu/Lobby/LobbyChooseStartTypeWidget.as':[],
 'GUI/MainMenu/Lobby/LobbyChapterSelectWidget.as':[],
 'Core/Aiming/Capabilities/AimingMouseInputCapability2D.as':[(24,39),(72,121)],
 'Core/Aiming/Capabilities/AimingMouseDirectionalOnlyInputCapability2D.as':[(45,90)],
 'Core/Aiming/PlayerAimingSettings.as':[(32,37)],
 'Core/Players/Debug/PlayerSwapControllerDevInput.as':[(23,30)],
}
OLD_SOURCES=['README.md','src/dual_capture.hpp','src/dual_queue.hpp','src/frame_delivery.hpp',
 'src/dual_session.hpp','src/viewport_bridge.hpp','src/viewport_bridge.cpp','src/viewport_clone.cpp',
 'src/runtime_topology.cpp','src/runtime_module.cpp','src/runtime_alloc.cpp','src/runtime_controller.cpp',
 'src/raw_registration_guard.hpp','tools/prepare_native.py','gui/GuiMenu.cs','menu/source/NativeKbmMenuBridgeV2.as']

def main():
    manifest={};excerpts=[]
    for relative,ranges in GAME_SOURCES.items():
        p=GAME/'Split/Script'/relative;manifest[str(p)]={'sha256':sha(p),'role':'game script'}
        lines=p.read_text(encoding='utf-8-sig').splitlines()
        for a,b in ranges:excerpts.append({'file':str(p),'start':a,'end':b,'lines':[{'line':i+1,'text':s} for i,s in enumerate(lines) if a<=i+1<=b]})
    for relative in OLD_SOURCES:
        p=OLD/relative;manifest[str(p)]={'sha256':sha(p),'role':'reference source'}
    commit=subprocess.run(['git','-C',str(OLD),'rev-parse','HEAD'],text=True,capture_output=True,check=True).stdout.strip()
    patterns={
      'shared_cursor':r'GetRelativeMouseCursorPosition|GetMouseCursorPosition|GetMousePosition|SetMousePosition',
      'mouse_exclusivity':r'OtherPlayerAimComp\.bIsUsingMouseAiming',
      'device_construction_candidate':r'FInputDeviceId\s*\(|AllocateNewInputDeviceId',
    }
    hits={k:[] for k in patterns}
    for p in (GAME/'Split/Script').rglob('*.as'):
        if not p.is_file():continue
        for i,line in enumerate(p.read_text(encoding='utf-8-sig',errors='replace').splitlines(),1):
            for name,pat in patterns.items():
                if re.search(pat,line):hits[name].append({'file':str(p),'line':i,'text':line.strip()})
    report={'reference_commit':commit,'manifest':manifest,'excerpts':excerpts,
            'searches':{k:{'pattern':patterns[k],'scope':'all readable .as scripts; lexical search only','hits':v} for k,v in hits.items()}}
    (ROOT/'reports/source_evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'reference_commit':commit,'hashed_sources':len(manifest),'search_hits':{k:len(v) for k,v in hits.items()}},indent=2))
if __name__=='__main__':main()
