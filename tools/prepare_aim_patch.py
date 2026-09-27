"""Generate a disabled-by-default, reviewable 2D mouse patch; never deploy."""
import difflib,json
from pathlib import Path
from audit_static import ROOT,GAME,sha
def main():
 relative='Core/Aiming/Capabilities/AimingMouseInputCapability2D.as'
 src=GAME/'Split/Script'/relative
 if sha(src)!='87dcbeb7794d85467d6fb6d7b9adc419c6d50856e5c4485208e1a9e2cd01d97e':raise SystemExit('Unsupported aiming script revision')
 raw=src.read_bytes();text=raw.decode('utf8');newline='\r\n' if '\r\n' in text else '\n'
 old=text.replace('\r\n','\n')
 new=old
 new='namespace DualKBMPrototype\n{\n\t// Host enables only during a validated local dual-mouse session.\n\tconst FConsoleVariable CVar_Independent2DAim("Haze.DualKBM.Independent2DAim", 0);\n}\n\n'+new
 new=new.replace('\tint ActiveCursorSetting = -1;','\tint ActiveCursorSetting = -1;\n\tbool bActiveIndependentCursor = false;')
 new=new.replace('\t\tAimComp.bIsUsingMouseAiming = true;', '\t\tAimComp.bIsUsingMouseAiming = true;\n\t\tbActiveIndependentCursor = DualKBMPrototype::CVar_Independent2DAim.GetInt() != 0;')
 new=new.replace('if (OtherPlayerAimComp.bIsUsingMouseAiming)','if (OtherPlayerAimComp.bIsUsingMouseAiming && DualKBMPrototype::CVar_Independent2DAim.GetInt() == 0)')
 anchor='\t\tif (Aim2DSettings::CVar_UseSystemCursor.GetInt() != 0 || Aim2DSettings::CVar_UseSystemSensitivity.GetInt() != 0)'
 replacement='\t\tconst bool bIndependentCursor = DualKBMPrototype::CVar_Independent2DAim.GetInt() != 0;\n\t\tif (!bIndependentCursor && (Aim2DSettings::CVar_UseSystemCursor.GetInt() != 0 || Aim2DSettings::CVar_UseSystemSensitivity.GetInt() != 0))'
 assert new.count(anchor)==1
 new=new.replace(anchor,replacement)
 new=new.replace('\t\t\tconst FVector2D InputVector =', '\t\t\tif (Resolution.X <= 0.0 || Resolution.Y <= 0.0)\n\t\t\t\treturn;\n\n\t\t\tconst FVector2D InputVector =')
 anchor='\t\tif (ActiveCursorSetting != Aim2DSettings::CVar_UseSystemCursor.GetInt() || ActiveSensitivitySetting != Aim2DSettings::CVar_UseSystemSensitivity.GetInt())'
 assert new.count(anchor)==1
 new=new.replace(anchor,anchor[:-1]+' || bActiveIndependentCursor != bIndependentCursor)')
 new=new.replace('\t\t\tActiveCursorSetting = Aim2DSettings::CVar_UseSystemCursor.GetInt();',
 '\t\t\tbActiveIndependentCursor = bIndependentCursor;\n\t\t\tActiveCursorSetting = Aim2DSettings::CVar_UseSystemCursor.GetInt();')
 new=new.replace('\t\t\tWidget::SetUseMouseCursor(\n', '\t\t\tif (bIndependentCursor)\n\t\t\t\tWidget::SetUseMouseCursor(this, false);\n\t\t\telse\n\t\t\t\tWidget::SetUseMouseCursor(\n')
 # If the host turns the switch off while both capabilities are active, retain
 # role 0 and let role 1 deactivate. Never leave both reading the shared cursor.
 anchor='\tbool ShouldDeactivate() const\n\t{\n'
 assert new.count(anchor)==1
 new=new.replace(anchor,anchor+'\t\tif (DualKBMPrototype::CVar_Independent2DAim.GetInt() == 0 && bActiveIndependentCursor && Player.IsZoe() && OtherPlayerAimComp.bIsUsingMouseAiming)\n\t\t\treturn true;\n\n')
 out=ROOT/'patches/independent_2d_aim';dest=out/'Split/Script'/relative;dest.parent.mkdir(parents=True,exist_ok=True)
 dest.write_bytes(new.replace('\n',newline).encode('utf8'))
 diff=''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/Split/Script/'+relative,tofile='b/Split/Script/'+relative))
 (out/'review.diff').write_text(diff,encoding='utf8')
 # Native compiler is unavailable for .as. Record structural checks only.
 checks={'source_unchanged':sha(src)==__import__('hashlib').sha256(raw).hexdigest(),
         'disabled_by_default':'"Haze.DualKBM.Independent2DAim", 0' in new,
         'balanced_braces':new.count('{')==new.count('}'),
         'per_player_attribute_preserved':'GetAttributeVector2D(AttributeVectorNames::RightStickRaw)' in new,
         'per_player_deprojection_preserved':'SceneView::DeprojectScreenToWorld_Relative(Player,' in new,
         'shared_cursor_gated':'if (!bIndependentCursor && (' in new}
 assert all(checks.values())
 report={'source':str(src),'source_sha256':sha(src),'output':str(dest.relative_to(ROOT)),
 'output_sha256':sha(dest),'diff_sha256':sha(out/'review.diff'),'checks':checks,
 'game_deployed':False,'script_compiled':False,
 'limitations':['Actual .as compiler and cache bypass untested','Native host must toggle switch with session lifecycle','Full-screen views, minigames and transitions require game testing']}
 (ROOT/'reports/aim_patch.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'structural_checks':len(checks),'compiled':False,'deployed':False}))
if __name__=='__main__':main()
