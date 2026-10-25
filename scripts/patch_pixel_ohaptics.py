#!/usr/bin/env python3
"""Adapt system O-Haptics segments and controls to the retained Pixel vibrator."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile
from patch_pixel_oppo_app_brand import class_hashes
from patch_pixel_haptic_feedback import sha, APKTOOL_SHA
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags

JAR_SHA = '4b007fcf0c5d6565de299c66a62ac9ee79878da2f0d9c40a03f8dc090266685d'
BASE = Path('com/android/server/vibrator')
HELPER = 'Lcom/android/server/vibrator/PixelHaptics;'


def patch_method(text, signature, injection):
    pattern = r'(?ms)^\.method ' + re.escape(signature) + r'\n.*?^\.end method'
    match = re.search(pattern, text)
    if not match:
        raise ValueError('Missing method: ' + signature)
    method = match[0]
    locals_match = re.search(r'\.locals (\d+)', method)
    if not locals_match:
        raise ValueError('Missing register declaration')
    if int(locals_match[1]) < 2:
        method = method[:locals_match.start()] + '.locals 2' + method[locals_match.end():]
    # Earlier patches can put executable guards before the first .line directive.
    # Enter before the first opcode, so their branch labels cannot bypass us.
    marker = re.search(r'(?m)^    (?:const|sget|iget|invoke|move|new-|if-|return|check|instance|monitor|throw|goto)\S*\s', method)
    if not marker:
        raise ValueError('Missing method prologue')
    guard = '''
    const-string v0, "panther"
    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_ohaptics_original
''' + injection + '\n    :pixel_ohaptics_original\n'
    method = method[:marker.start()] + '\n' + guard + method[marker.start():]
    return text[:match.start()] + method + text[match.end():]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('input', 'decoded', 'helper-dex', 'work', 'apktool', 'dexdump'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    if sha(args.input) != JAR_SHA or sha(args.apktool) != APKTOOL_SHA:
        raise ValueError('Unexpected input JAR/tool')
    args.work.mkdir(parents=True, exist_ok=False)
    source = args.decoded / 'smali_classes2'
    before = class_hashes(source)
    assembly = args.work / 'assemble'
    shutil.copytree(source, assembly / 'smali')
    shutil.copyfile(args.decoded / 'apktool.yml', assembly / 'apktool.yml')
    ext = assembly / 'smali' / BASE / 'VibratorManagerServiceExtImpl.smali'
    text = ext.read_text()
    text = patch_method(text, 'public convertVibrationEffect(Landroid/os/CombinedVibration;Lcom/android/server/vibrator/VibrationSession$CallerInfo;)Landroid/os/CombinedVibration;',
        '    invoke-static {p1, p2}, '+HELPER+'->convert(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;\n    move-result-object v0\n    check-cast v0, Landroid/os/CombinedVibration;\n    return-object v0\n')
    text = patch_method(text, 'public getVibratorTouchStyle()I',
        '    invoke-static {}, '+HELPER+'->getStyle()I\n    move-result v0\n    return v0\n')
    text = patch_method(text, 'public setVibratorTouchStyle(I)V',
        '    invoke-static {p1}, '+HELPER+'->setStyle(I)V\n    return-void\n')
    text = patch_method(text, 'public setVibratorStrength(I)V',
        '    invoke-static {p1}, '+HELPER+'->setStrength(I)V\n    return-void\n')
    text = patch_method(text, 'public getCurrentVibrationIntensity(I)I',
        '    invoke-static {p1}, '+HELPER+'->getStrength(I)I\n    move-result v0\n    if-ltz v0, :pixel_ohaptics_original\n    return v0\n')
    text = patch_method(text, 'public transferEffectToWaveform(Landroid/os/CombinedVibration;)Landroid/os/CombinedVibration;', '    return-object p1\n')
    anchor = '    iput-object p1, p0, Lcom/android/server/vibrator/VibratorManagerServiceExtImpl;->mContext:Landroid/content/Context;'
    if text.count(anchor) != 1:
        raise ValueError('Unexpected vibrator initialization')
    text = text.replace(anchor, anchor+'\n\n    invoke-static {p1}, '+HELPER+'->init(Landroid/content/Context;)V', 1)
    ext.write_text(text)
    provider = assembly / 'smali' / BASE / 'OplusHapticFeedbackVibrationProvider.smali'
    provider.write_text(patch_method(provider.read_text(), 'public getOverrideVibrationForHapticFeedback(I)Landroid/os/VibrationEffect;',
        '    invoke-static {p1}, '+HELPER+'->frameworkEffect(I)Landroid/os/VibrationEffect;\n    move-result-object v0\n    return-object v0\n'))
    settings = assembly / 'smali' / BASE / 'VibrationSettingsExtImpl.smali'
    text = settings.read_text()
    text = text.replace('.method public constructor <init>(Ljava/lang/Object;)V\n    .locals 1', '.method public constructor <init>(Ljava/lang/Object;)V\n    .locals 2', 1)
    anchor = '    iput-boolean v0, p0, Lcom/android/server/vibrator/VibrationSettingsExtImpl;->mIsLinearMotorVibratorSupported:Z'
    if text.count(anchor) != 1:
        raise ValueError('Unexpected intensity adapter')
    text = text.replace(anchor, anchor+'''
    const-string v0, "panther"
    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_intensity_original
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/android/server/vibrator/VibrationSettingsExtImpl;->mIsLinearMotorVibratorSupported:Z
    :pixel_intensity_original
''', 1)
    settings.write_text(text)
    expected = class_hashes(assembly / 'smali')
    def run(command, name):
        with (args.work / name).open('w') as log:
            subprocess.run([str(a) for a in command], stdout=log, stderr=subprocess.STDOUT, check=True)
    built = args.work / 'haptics-dex.jar'
    java = ['java', '-XX:+UseSerialGC', '-XX:ActiveProcessorCount=2', '-Xmx2g']
    run([*java,'-jar',args.apktool,'b',assembly,'-o',built], 'build.log')
    output = args.work / 'oplus-services.jar'
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(built) as compiled, zipfile.ZipFile(output,'w') as new:
        flags = hiddenapi_flags(old.read('classes2.dex'))
        dex = compiled.read('classes.dex')
        if hiddenapi_flags(dex) != flags:
            dex = restore_hiddenapi_flags(dex, flags)
        assert hiddenapi_flags(dex) == flags
        if 'classes4.dex' in old.namelist():
            raise ValueError('Helper DEX name already used')
        for info in old.infolist():
            new.writestr(info, dex if info.filename == 'classes2.dex' else old.read(info.filename))
        new.writestr('classes4.dex', args.helper_dex.read_bytes())
    with zipfile.ZipFile(built,'w') as verify:
        verify.writestr('classes.dex',dex)
    (args.work/'verified.dex').write_bytes(dex)
    run([args.dexdump,'-c',args.work/'verified.dex'],'dexdump.log')
    run([args.dexdump,'-c',args.helper_dex],'helper-dexdump.log')
    run([*java,'-jar',args.apktool,'d','-r','-o',args.work/'roundtrip',built],'roundtrip.log')
    after = class_hashes(args.work/'roundtrip/smali')
    changes = sorted(k for k in before if before[k] != after[k])
    allowed = sorted(str(BASE/(name+'.smali')) for name in ['VibratorManagerServiceExtImpl','OplusHapticFeedbackVibrationProvider','VibrationSettingsExtImpl'])
    if expected != after or changes != allowed:
        raise ValueError('Unexpected rebuilt class changes')
    with zipfile.ZipFile(args.input) as old, zipfile.ZipFile(output) as new:
        if any(old.read(n) != new.read(n) for n in old.namelist() if n != 'classes2.dex'):
            raise ValueError('Unrelated JAR entries changed')
    report = {'input_sha256':JAR_SHA,'output_sha256':sha(output),'changed_classes':changes,
              'unchanged_other_classes':len(before)-3,'hiddenapi_flags_preserved':len(flags),
              'helper_dex_sha256':sha(args.helper_dex),'runtime_verified':False,
              'vendor_hal_changed':False,'standard_intensity_policy_retained':True}
    (args.work/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
