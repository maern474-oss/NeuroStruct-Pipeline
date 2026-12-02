"""Safe, non-overwriting tar/zip extraction. Reject links and special members."""
import argparse, tarfile, zipfile, shutil, stat, json
from pathlib import Path, PurePosixPath
from .common import new_output,sha256

def safe_member(name):
    p=PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or '\\' in name or not p.parts:raise ValueError(f'Unsafe archive member: {name}')
    return p

def extract(source,out,max_bytes):
    src=Path(source).resolve(strict=True)
    if zipfile.is_zipfile(src):
        archive=zipfile.ZipFile(src); members=[]
        for i in archive.infolist():
            mode=(i.external_attr>>16)&0o170000
            if mode not in (0,stat.S_IFDIR,stat.S_IFREG):raise ValueError('Nonregular member: '+i.filename)
            members.append((safe_member(i.filename),i.is_dir(),i.file_size,i))
        opener=archive.open
    else:
        archive=tarfile.open(src,'r:*');members=[]
        for i in archive.getmembers():
            if not (i.isdir() or i.isfile()):raise ValueError('Nonregular member: '+i.name)
            members.append((safe_member(i.name),i.isdir(),i.size,i))
        opener=archive.extractfile
    with archive:
        names=[str(p) for p,_,_,_ in members]
        if len(names)!=len(set(names)):raise ValueError('Duplicate archive paths')
        total=sum(n for _,d,n,_ in members if not d)
        if total>max_bytes:raise ValueError('Expanded byte limit exceeded')
        target=new_output(out,[src]); (target/'EXTRACTION_STATUS.json').write_text(json.dumps({'status':'INCOMPLETE','source':str(src),'sha256':sha256(src)}))
        for p,d,n,i in members:
            dest=target/'data'/p
            if d:dest.mkdir(parents=True,exist_ok=True);continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            with opener(i) as f, dest.open('xb') as g:shutil.copyfileobj(f,g,1024*1024)
            if dest.stat().st_size!=n:raise ValueError('Size mismatch: '+str(p))
        (target/'EXTRACTION_STATUS.json').write_text(json.dumps({'status':'COMPLETE','source':str(src),'sha256':sha256(src),'members':len(members),'bytes':total},indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',required=True);p.add_argument('--output',required=True);p.add_argument('--max-gib',type=float,required=True);a=p.parse_args();extract(a.archive,a.output,int(a.max_gib*1024**3))
