#!/usr/bin/env python3
"""Experimental Pixel hardware CIL import; requires a full compiler check afterward.

Preserves direct rules for nine Pixel app domains and their private attributes.
This is not a complete SELinux policy or a runtime hardware validation.
"""
from pathlib import Path
import re,json,shutil,hashlib,argparse
from check_policy import policy_inputs

p=argparse.ArgumentParser(description="Prepare an offline Pixel hardware policy fragment; does not modify a phone")
p.add_argument("--base-policy",type=Path,required=True)
p.add_argument("--stock-device",type=Path,required=True)
p.add_argument("--vendor",type=Path,required=True)
p.add_argument("--output",type=Path,required=True)
p.add_argument("--include-native-services",action='store_true')
args=p.parse_args()
base=args.base_policy
out=args.output
if out.exists():raise RuntimeError('Use a fresh experiment directory')
def parse(line):
 tokens=re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+',line)
 pos=0
 def walk():
  nonlocal pos
  t=tokens[pos];pos+=1
  if t!='(':return t
  seq=[]
  while tokens[pos]!=')':seq.append(walk())
  pos+=1
  return seq
 result=walk()
 if pos!=len(tokens):raise ValueError('Trailing CIL tokens')
 return result
def forms(path):
 result=[]
 for line in path.read_text().splitlines():
  if line.startswith('('):result.append((parse(line),line))
 return result
current=[]
_, inputs=policy_inputs(base/'system/system/etc/selinux',base/'system_ext/etc/selinux',base/'product/etc/selinux',args.vendor)
input_records=[]
for path in inputs:
 current.extend(forms(path))
 input_records.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
known={f[1] for f,_ in current if f[0] in ('type','typeattribute')}
provided=set(known)
stock=[]
expected_stock = {
 'system_ext/etc/selinux/system_ext_sepolicy.cil': 'c9eecbece5799fe408d3dc7b693ae1ad61c319c69d4342a9d370a98a5108c1bb',
 'product/etc/selinux/product_sepolicy.cil': 'f828681ab0cfffa3e66bf1ff828632d1c7868a91401e499c5e3282b9eee3203f',
}
for partition in ('system_ext/etc/selinux/system_ext_sepolicy.cil','product/etc/selinux/product_sepolicy.cil'):
 path=args.stock_device/partition
 if hashlib.sha256(path.read_bytes()).hexdigest() != expected_stock[partition]:
  raise ValueError('Unrecognized Pixel policy input: '+partition)
 stock.extend(forms(path))
 input_records.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
types={f[1]:line for f,line in stock if f[0]=='type'}
attrs={f[1]:line for f,line in stock if f[0]=='typeattribute'}
requested=set('vendor_ims_app vendor_ims_remote_app vendor_qualifiednetworks_app vendor_rcs_app vendor_rcs_service_app grilservice_app oemrilservice_app euiccpixel_app vendor_pbcs_app'.split())
native=set('gs_watchdogd edgetpu_app_server bluetooth_gci'.split()) if args.include_native_services else set()
native_targets=native|{name+'_exec' for name in native}
requested.update(native)
subjects=requested
if subjects-types.keys():raise RuntimeError('Unknown Pixel hardware domains: '+str(subjects-types.keys()))
selected=[];needed=set(subjects)
def atoms(f):
 for x in f:
  if isinstance(x,list):yield from atoms(x)
  else:yield x
for f,line in stock:
 if f[0] in ('allow','dontaudit','auditallow','allowx','neverallow','neverallowx','typetransition','typechange','typemember') and (f[1] in subjects or len(f)>2 and f[2] in native_targets or f[0]=='typetransition' and f[-1] in native):
  selected.append(line)
  needed.update(set(atoms(f)) & types.keys() - known)
# Private generated attributes from two builds can share numerical names.
# Import only attributes required by selected rules, under a fresh namespace.
private={name for name in attrs if re.match(r'(system_ext|product)_typeattr_\d+$',name)}
required_private=set()
for line in selected:required_private.update(set(atoms(parse(line))) & private)
sets={f[1]: (f,line) for f,line in stock if f[0]=='typeattributeset' and f[1] in private}
queue=list(required_private)
while queue:
 name=queue.pop()
 if name not in sets:raise RuntimeError('Missing private attribute expression: '+name)
 leaves=set(atoms(sets[name][0][2]));needed.update(leaves & types.keys() - known)
 for dep in leaves & private - required_private:
  required_private.add(dep);queue.append(dep)
rename={name:'coloros_pixel_'+name for name in required_private}
def namespaced(line):
 return re.sub(r'\b(?:system_ext|product)_typeattr_\d+\b',lambda m:rename.get(m.group(),m.group()),line)
lines=[types[t] for t in sorted(needed) if t not in known]
for f,line in stock:
 if f[0]=='roletype' and f[2] in needed:lines.append(line)
for name in sorted(required_private):
 lines.append(namespaced(attrs[name]));lines.append(namespaced(sets[name][1]))
for f,line in stock:
 if f[0]!='typeattributeset' or f[1] in private:continue
 members=f[2]
 if not isinstance(members,list):raise RuntimeError('Unexpected set syntax')
 touched=set(atoms(members)) & needed
 if not touched:continue
 if any(isinstance(x,list) for x in members):raise RuntimeError('Review non-flat public Pixel set before importing: '+f[1])
 if f[1] not in known:
  if f[1] not in attrs:raise RuntimeError('Undeclared Pixel attribute: '+f[1])
  lines.append(attrs[f[1]]);known.add(f[1])
 lines.append('(typeattributeset '+f[1]+' ('+' '.join(sorted(touched))+'))')
lines += [namespaced(line) for line in selected]
lines=list(dict.fromkeys(lines))
shutil.copytree(base,out)
p=out/'system_ext/etc/selinux/system_ext_sepolicy.cil'
p.write_text(p.read_text()+'\n;; Pixel hardware domain experiment; imported from intact DP11 policy.\n'+'\n'.join(lines)+'\n')
report={'experiment_only':True,'flashable_on_pixel':False,'subjects':sorted(subjects),'new_types':sorted(needed-provided),'imported_statements':len(lines),'imported_allow_rules':sum(parse(line)[0]=='allow' for line in lines),'inputs':input_records,'vendor_modified':False,'runtime_hardware_verified':False}
(out/'radio-policy-import.json').write_text(json.dumps(report,indent=2)+'\n')
(out/'pixel-radio-fragment.cil').write_text('\n'.join(lines)+'\n')
print(json.dumps(report,indent=2))
