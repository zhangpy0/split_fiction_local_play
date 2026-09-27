from audit_static import PE,GAME,ROOT
import json
p=PE(GAME/'Split/Binaries/Win64/SplitFiction.exe')
r={k:p.find(k) for k in ['XInputGetState','XInputGetCapabilities','xinput1_4.dll','xinput1_3.dll','XInputSetState','InputDeviceId','HazeOnline']}
(ROOT/'reports/identity_backend_strings.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r,indent=2))
