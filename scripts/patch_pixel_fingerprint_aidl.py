#!/usr/bin/env python3
"""Route Pixel fingerprint initialization through its declared native AIDL service."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import zipfile
from patch_pixel_oppo_app_brand import class_hashes
from patch_pixel_haptic_feedback import sha, APKTOOL_SHA
from dex_hiddenapi import hiddenapi_flags, restore_hiddenapi_flags

JAR_SHA = 'c120105fa5470353bae777679cfad42d0f5d3f7831724e61b977c8a22842926c'
CLASS = Path('com/android/server/biometrics/AuthService.smali')
CLASS_SHA = 'f565cc359d046c92f9785a37bdc1eb27b1281020ee3cc7d80cfb3d42fae10756'
INJECTION = '''
    const-string v3, "panther"
    sget-object v4, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v3, v4}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v3
    if-eqz v3, :pixel_original_fp_aidl
    const/4 v0, 0x1
    :pixel_original_fp_aidl
'''



def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('input','decoded','work','apktool','dexdump'):
        p.add_argument('--'+name,type=Path,required=True)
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
    method='.method static constructor <clinit>()V\n    .locals 4\n'
    anchor='    sput-boolean v0, Lcom/android/server/biometrics/AuthService;->AIDL_SUPPORT:Z'
    if text.count(method)!=1 or text.count(anchor)!=1:raise ValueError('Unexpected AIDL routing initializer')
    target.write_text(text.replace(method,method.replace('.locals 4','.locals 5'),1).replace(anchor,INJECTION+anchor,1))
    expected=class_hashes(assembly/'smali')
    def run(command,name):
        with (args.work/name).open('w') as log:subprocess.run([str(a) for a in command],stdout=log,stderr=subprocess.STDOUT,check=True)
    java=['java','-XX:+UseSerialGC','-XX:ActiveProcessorCount=2','-Xmx2g']
    built=args.work/'fingerprint-dex.jar'
    run([*java,'-jar',args.apktool,'b',assembly,'-o',built],'build.log')
    output=args.work/'services.jar'
    with zipfile.ZipFile(args.input) as old,zipfile.ZipFile(built) as compiled,zipfile.ZipFile(output,'w') as new:
        flags=hiddenapi_flags(old.read('classes.dex'));dex=compiled.read('classes.dex')
        if hiddenapi_flags(dex)!=flags:dex=restore_hiddenapi_flags(dex,flags)
        assert hiddenapi_flags(dex)==flags
        for info in old.infolist():new.writestr(info,dex if info.filename=='classes.dex' else old.read(info.filename))
    (args.work/'verified.dex').write_bytes(dex)
    run([args.dexdump,'-c',args.work/'verified.dex'],'dexdump.log')
    with zipfile.ZipFile(built,'w') as verify:verify.writestr('classes.dex',dex)
    run([*java,'-jar',args.apktool,'d','-r','-o',args.work/'roundtrip',built],'roundtrip.log')
    after=class_hashes(args.work/'roundtrip/smali')
    if after!=expected or [k for k in before if before[k]!=after[k]]!=[str(CLASS)]:raise ValueError('Unexpected class changes')
    report={'input_sha256':JAR_SHA,'output_sha256':sha(output),'changed_class':str(CLASS),
            'unchanged_other_classes':len(before)-1,'hiddenapi_flags_preserved':len(flags),
            'native_aidl_routing':True,'hardware_guard':'panther','authentication_checks_modified':False,
            'templates_modified':False,'vendor_modified':False,'runtime_verified':False}
    (args.work/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':main()
