"""Read-only discovery of existing FreeSurfer products; explicit identity review."""
import argparse,csv,re
from pathlib import Path
from .common import write_csv,token

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',required=True);p.add_argument('--dataset',required=True);p.add_argument('--adapter',choices=['abide','bids','manual'],default='manual');p.add_argument('--output',required=True);a=p.parse_args()
    root=Path(a.root).resolve(strict=True);token(a.dataset); rows=[]
    for d in sorted(root.iterdir()):
        if not d.is_dir() or d.is_symlink() or d.name.startswith(('.', 'fsaverage')):continue
        if not any((d/x).is_dir() for x in ('stats','scripts','mri','surf')):continue
        site=uid=visit=archive='';state='REVIEW'
        if a.adapter=='abide':
            m=re.fullmatch(r'ABIDEI{1,2}_(.+?)_(\d{5,8})_(session_\d+|baseline|followup(?:_\d+)?)',d.name)
            if m:
                site,uid,visit=m.groups(); k=re.fullmatch(r'(KKI_1)_(\d{5})_(\d{5})',site)
                if k:
                    site,lo,hi=k.groups();archive=lo+'_'+hi
                    if not int(lo)<=int(uid)<=int(hi):state='ARCHIVE_RANGE_REVIEW'
                if state!='ARCHIVE_RANGE_REVIEW':state='PARSED_REVIEW'
        elif a.adapter=='bids':
            m=re.fullmatch(r'sub-([A-Za-z0-9]+)(?:_ses-([A-Za-z0-9]+))?',d.name)
            if m:uid,visit=m.groups();visit=visit or 'single';state='SITE_REQUIRED'
        rows.append(dict(dataset=a.dataset,site=site,subject_id=uid,visit=visit,path=str(d),archive_id=archive,identity_review=state))
    out=Path(a.output).resolve()
    if root==out or root in out.parents:raise ValueError('Output must be outside source root')
    write_csv(out,rows,['dataset','site','subject_id','visit','path','archive_id','identity_review']);print(f'{len(rows)} candidates; verify identities and fill missing fields before use')
