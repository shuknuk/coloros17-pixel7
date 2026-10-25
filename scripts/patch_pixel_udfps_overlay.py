#!/usr/bin/env python3
"""Select the existing Android optical overlay inside Pixel SystemUI."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import zipfile
from patch_pixel_oppo_app_brand import class_hashes
from patch_pixel_haptic_feedback import sha, APKTOOL_SHA
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags

JAR_SHA = 'fa498e93123715c84a850b12ba3ca4feb492452243d8956431e530e67872f025'
CLASS = Path('android/hardware/fingerprint/FingerprintManager.smali')
CLASS_SHA = '28e41c1df4514dd116a1728d934ca6f7fd530b5324256b0f7a285527a8e4b2d7'
INJECTION = '''
    invoke-static {p1}, Landroid/hardware/fingerprint/PixelUdfps;->configure(Ljava/lang/Object;)V
'''




def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('input','decoded','work','apktool','dexdump'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--helper-dex',type=Path,required=True)
    args = p.parse_args()
    source=args.decoded/'smali'
    if sha(args.input)!=JAR_SHA or sha(source/CLASS)!=CLASS_SHA or sha(args.apktool)!=APKTOOL_SHA:
        raise ValueError('Unexpected fingerprint AIDL routing inputs')
    args.work.mkdir(parents=True,exist_ok=False)
    before=class_hashes(source)
    assembly=args.work/'assemble'
    shutil.copytree(source,assembly/'smali')
    shutil.copyfile(args.decoded/'apktool.yml',assembly/'apktool.yml')
    target=assembly/'smali'/CLASS
    text=target.read_text()
    anchor='    invoke-interface {v0, p1}, Landroid/hardware/fingerprint/IFingerprintService;->setUdfpsOverlayController(Landroid/hardware/fingerprint/IUdfpsOverlayController;)V'
    if text.count(anchor)!=1:raise ValueError('Unexpected overlay registration')
    ui_event='    invoke-interface {v0, p1, p2, p3, p4}, Landroid/hardware/fingerprint/IFingerprintService;->onUdfpsUiEvent(IJI)V'
    if text.count(ui_event)!=1:raise ValueError('Unexpected UDFPS UI event')
    text=text.replace(anchor,anchor+INJECTION,1)
    target.write_text(text.replace(ui_event,ui_event+'\n    invoke-static {p1}, Landroid/hardware/fingerprint/PixelUdfps;->onUiEvent(I)V\n',1))
    expected=class_hashes(assembly/'smali')
    def run(command,name):
        with (args.work/name).open('w') as log:subprocess.run([str(a) for a in command],stdout=log,stderr=subprocess.STDOUT,check=True)
    java=['java','-XX:+UseSerialGC','-XX:ActiveProcessorCount=2','-Xmx2g']
    built=args.work/'fingerprint-dex.jar'
    run([*java,'-jar',args.apktool,'b',assembly,'-o',built],'build.log')
    output=args.work/'framework.jar'
    with zipfile.ZipFile(args.input) as old,zipfile.ZipFile(built) as compiled,zipfile.ZipFile(output,'w') as new:
        flags=hiddenapi_flags(old.read('classes2.dex'));dex=compiled.read('classes.dex')
        if hiddenapi_flags(dex)!=flags:dex=restore_hiddenapi_flags(dex,flags)
        assert hiddenapi_flags(dex)==flags
        for info in old.infolist():new.writestr(info,dex if info.filename=='classes2.dex' else old.read(info.filename))
        if 'classes7.dex' in old.namelist():raise ValueError('Unexpected extra DEX')
        new.writestr('classes7.dex',args.helper_dex.read_bytes())
    (args.work/'verified.dex').write_bytes(dex)
    run([args.dexdump,'-c',args.work/'verified.dex'],'dexdump.log')
    with zipfile.ZipFile(built,'w') as verify:verify.writestr('classes.dex',dex)
    run([*java,'-jar',args.apktool,'d','-r','-o',args.work/'roundtrip',built],'roundtrip.log')
    after=class_hashes(args.work/'roundtrip/smali')
    if after!=expected or [k for k in before if before[k]!=after[k]]!=[str(CLASS)]:raise ValueError('Unexpected class changes')
    report={'input_sha256':JAR_SHA,'output_sha256':sha(output),'changed_class':str(CLASS),
            'unchanged_other_classes':len(before)-1,'hiddenapi_flags_preserved':len(flags),
            'native_android_overlay':True,'helper_dex_sha256':sha(args.helper_dex),'hardware_guard':'panther','authentication_checks_modified':False,
            'templates_modified':False,'vendor_modified':False,'runtime_verified':False}
    (args.work/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':main()
