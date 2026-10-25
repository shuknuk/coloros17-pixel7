#!/usr/bin/env python3
"""Stage checked haptics/fingerprint JARs and original Pixel Camera capabilities."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('tree','haptics','fingerprint','pixel-metadata','output'):
        p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    records=[]
    for folder,name in [(args.haptics,'oplus-services.jar'),(args.fingerprint,'oplus-framework.jar')]:
        report=json.loads((folder/'report.json').read_text());source=folder/name;dest=args.tree/'system/system/framework'/name
        if digest(source)!=report['output_sha256'] or digest(dest)!=report['input_sha256']:raise ValueError('Framework checksum mismatch: '+name)
        shutil.copyfile(dest,args.output/('before-'+name));shutil.copyfile(source,dest)
        shutil.copyfile(folder/'report.json',args.output/(name+'.json'));records.append({'path':str(dest.relative_to(args.tree)),'sha256':digest(dest)})
    root=Path(__file__).resolve().parents[1]
    additions=[(root/'rom/permissions/oplus.panther.haptics.xml','system_ext/etc/permissions/oplus.panther.haptics.xml'),
               (root/'rom/permissions/panther-pixel-camera.xml','system_ext/etc/permissions/panther-pixel-camera.xml')]
    # Verify each declared Pixel capability exists in the retained factory metadata.
    native=set()
    for path in (args.pixel_metadata/'product/etc/sysconfig').glob('pixel_experience_*.xml'):
        native.update(n.get('name') for n in ET.parse(path).getroot().findall('feature'))
    for feature in ET.parse(additions[1][0]).getroot().findall('feature'):
        if feature.get('name') not in native:raise ValueError('Not an original Pixel capability')
    for source,relative in additions:
        dest=args.tree/relative
        if dest.exists():raise FileExistsError(dest)
        shutil.copyfile(source,dest);records.append({'path':relative,'sha256':digest(dest)})
    for kind in ['fs_config','file_contexts']:
        path=args.tree/('config/system_ext_'+kind);before=path.read_text();shutil.copyfile(path,args.output/('before-'+path.name))
        extra=[]
        for _,relative in additions:
            if any(l.split()[0]==relative for l in before.splitlines()):raise ValueError('Metadata already staged')
            extra.append(relative+' 0 0 0644' if kind=='fs_config' else '/'+re.escape(relative)+' u:object_r:system_file:s0')
        path.write_text(before.rstrip()+'\n'+'\n'.join(extra)+'\n')
    report={'files':records,'vendor_modified':False,'biometric_templates_modified':False,'app_signatures_changed':False,
            'native_qcom_richtap_features_enabled':False,'pixel_features_verified_against_factory':True}
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('Staged',len(records),'verified hardware adaptation files.')


if __name__=='__main__':main()
