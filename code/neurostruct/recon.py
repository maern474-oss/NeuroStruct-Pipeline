"""Frozen reconstruction plan, environment checks, and bounded Slurm execution."""
import argparse,csv,datetime,json,math,os,shlex,shutil,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from .common import read_csv,token,new_output,sha256,write_csv
from .extract_stats import DK

REQUIRED=['mri/aparc+aseg.mgz','mri/T1.mgz','mri/brainmask.mgz','mri/orig.mgz','mri/aseg.mgz','mri/wm.mgz','stats/aseg.stats']+[f'surf/{h}.{s}' for h in ('lh','rh') for s in ('white','pial')]+[f'surf/{h}.thickness' for h in ('lh','rh')]+[f'label/{h}.aparc.annot' for h in ('lh','rh')]+[f'stats/{h}.aparc.stats' for h in ('lh','rh')]

def validate(p):
    p=Path(p); reasons=[]
    for rel in REQUIRED:
        f=p/rel
        if not f.is_file() or f.stat().st_size==0:reasons.append('missing_or_empty:'+rel)
    if not (p/'scripts/recon-all.done').is_file():reasons.append('done_missing')
    if list((p/'scripts').glob('IsRunning*')):reasons.append('running_marker')
    log=p/'scripts/recon-all.log';text=log.read_text(errors='replace') if log.is_file() else ''
    import re
    endings=re.findall(r'finished without error|exited with errors?',text,re.I)
    if not endings or endings[-1].lower()!='finished without error':reasons.append('last_terminal_not_success')
    versions=set(re.findall(r'freesurfer[^\n/ ]*?-(\d+\.\d+\.\d+)(?:-|\b)',text,re.I))
    if versions!={'7.4.1'}:reasons.append('version_not_verified:'+','.join(sorted(versions)))
    for h in ('lh','rh'):
        f=p/f'stats/{h}.aparc.stats';head=None;values={};duplicates=set()
        if f.is_file():
            for line in f.read_text(errors='replace').splitlines():
                if line.startswith('# ColHeaders '):head=line.split()[2:];continue
                if not line.strip() or line.startswith('#') or not head:continue
                a=line.split()
                try:
                    region=a[head.index('StructName')];v=float(a[head.index('ThickAvg')])
                except (IndexError,ValueError):continue
                if region in values:duplicates.add(region)
                values[region]=v
        bad=[r for r in DK if r not in values or r in duplicates or not math.isfinite(values[r]) or values[r]<=0]
        if bad:reasons.append(h+'_invalid_DK:'+','.join(bad))
    return reasons

def config(path):
    c=json.loads(Path(path).read_text()); fs=Path(c['freesurfer_home']).expanduser().resolve(); template=Path(c['fsaverage']).expanduser().resolve(); license=Path(c['license']).expanduser().resolve()
    for f in (fs/'SetUpFreeSurfer.sh',fs/'bin/recon-all',license,template/'surf/lh.white',template/'mri/brain.mgz',template/'label/lh.aparc.annot'):
        if not f.is_file() or f.stat().st_size==0:raise ValueError(f'Missing environment file: {f}')
    # 模板必须是实际可用目录；不修补或覆盖已有模板。
    for f in template.rglob('*'):
        if f.is_symlink() and not f.exists():raise ValueError('Broken template link: '+str(f))
    if c.get('version')!='7.4.1':raise ValueError('Only 7.4.1 is the baseline')
    for k in ('workers','threads','cpus','memory_gib'):
        if type(c[k]) is not int or c[k]<1:raise ValueError('Positive integer required: '+k)
    if c['workers']*c['threads']>c['cpus']:raise ValueError('Thread budget exceeds CPU allocation')
    c.update(freesurfer_home=str(fs),fsaverage=str(template),license=str(license));return c

def env(c):
    e=os.environ.copy();e.update(FREESURFER_HOME=c['freesurfer_home'],FS_LICENSE=c['license'],OMP_NUM_THREADS=str(c['threads']),ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=str(c['threads']),OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    cmd=['bash','-c','source "$FREESURFER_HOME/SetUpFreeSurfer.sh" >/dev/null && env -0']
    r=subprocess.run(cmd,env=e,check=True,stdout=subprocess.PIPE)
    e.update(dict(x.split('=',1) for x in r.stdout.decode().split('\0') if '=' in x));e.update(FS_LICENSE=c['license'],OMP_NUM_THREADS=str(c['threads']),ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=str(c['threads']),OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1');return e

def doctor(c):
    e=env(c);r=subprocess.run([str(Path(c['freesurfer_home'])/'bin/recon-all'),'-version'],env=e,check=True,capture_output=True,text=True);version=r.stdout+r.stderr
    if not __import__('re').search(r'(?<![\d.])7\.4\.1(?![\d.])',version):raise ValueError('Unexpected FreeSurfer version: '+version)
    print(version.strip());print('Template and CPU configuration checked; run compute-node pilot before full reconstruction.')
    return e

def plan(manifest,c,out):
    rows=read_csv(manifest,['product_id','dataset','site','subject_id','visit','expected_t1','t1_paths_json']);seen=set();frozen=[];allpaths=[]
    for r in rows:
        for k in ('product_id','dataset','site','subject_id','visit'):token(r[k])
        if r['product_id'] in seen:raise ValueError('Duplicate product_id')
        seen.add(r['product_id']);paths=json.loads(r['t1_paths_json']);uniq={}
        if not isinstance(paths,list) or not all(isinstance(x,str) for x in paths):raise ValueError('t1_paths_json must be a list of paths')
        for path in paths:
            p=Path(path).expanduser();p=p if p.is_absolute() else Path(manifest).resolve().parent/p;p=p.resolve(strict=True)
            if not p.is_file() or not p.name.lower().endswith(('.nii','.nii.gz','.mgz','.mgh')):raise ValueError('Unsupported T1 file: '+str(p))
            h=sha256(p);uniq.setdefault(h,str(p));allpaths.append(p)
        if int(r['expected_t1'])<1 or len(uniq)!=int(r['expected_t1']):raise ValueError('Distinct T1 count mismatch: '+r['product_id'])
        r['inputs']=[{'path':v,'sha256':k} for k,v in uniq.items()];frozen.append(r)
    # Exact same bytes across visits are suspicious, not an automatic exclusion.
    hashes={}
    for r in frozen:
        for i in r['inputs']:
            if i['sha256'] in hashes:print('REVIEW duplicate scan across tasks:',hashes[i['sha256']],r['product_id'])
            hashes[i['sha256']]=r['product_id']
    root=new_output(out,allpaths+[Path(c['fsaverage']),Path(c['freesurfer_home'])]);(root/'PLAN.json').write_text(json.dumps({'config':c,'tasks':frozen},indent=2));print('FROZEN:',root,len(frozen),'tasks; inspect PLAN.json before submission')

def run(path,local):
    root=Path(path).resolve();p=json.loads((root/'PLAN.json').read_text());c=p['config'];tasks=p['tasks']
    if not os.environ.get('SLURM_JOB_ID') and not local:raise ValueError('Run in a Slurm allocation or explicitly use --local')
    if hasattr(os,'sched_getaffinity') and c['workers']*c['threads']>len(os.sched_getaffinity(0)):raise ValueError('Not enough allocated CPUs')
    e=doctor(c); (root/'RUN_STARTED').open('x').close(); subjects=root/'subjects';subjects.mkdir(); (subjects/'fsaverage').symlink_to(c['fsaverage'],target_is_directory=True);logs=root/'logs';logs.mkdir()
    def one(r):
        name=r['product_id']; start=time.monotonic();ret=-1;issues=[];cmd=[str(Path(c['freesurfer_home'])/'bin/recon-all'),'-sd',str(subjects),'-s',name]
        try:
            for i in r['inputs']:
                if sha256(i['path'])!=i['sha256']:raise ValueError('Input changed: '+i['path'])
                cmd+=['-i',i['path']]
            cmd+=['-all','-openmp',str(c['threads'])]
            if (subjects/name).exists():raise ValueError('Output collision')
            with (logs/(name+'.log')).open('x') as f:
                f.write(shlex.join(cmd)+'\n');f.flush();ret=subprocess.run(cmd,env=e,stdout=f,stderr=subprocess.STDOUT).returncode
            issues=validate(subjects/name)
        except Exception as ex:issues=[str(ex)]
        return dict(product_id=name,status='ENGINEERING_PASS' if ret==0 and not issues else 'REVIEW',exit_code=ret,seconds=round(time.monotonic()-start,2),issues=';'.join(issues),command=json.dumps(cmd))
    with (root/'SUMMARY.csv').open('x',newline='') as f,ThreadPoolExecutor(max_workers=c['workers']) as pool:
        w=csv.DictWriter(f,fieldnames=['product_id','status','exit_code','seconds','issues','command']);w.writeheader();f.flush()
        n=0;bad=0
        for future in as_completed([pool.submit(one,r) for r in tasks]):
            row=future.result();w.writerow(row);f.flush();n+=1;bad+=row['status']!='ENGINEERING_PASS';print(f'{n}/{len(tasks)} {row["product_id"]} {row["status"]} review={bad}',flush=True)
    (root/'RUN_FINISHED').write_text(str(datetime.datetime.now()));return 2 if bad else 0

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    d=sub.add_parser('doctor');d.add_argument('--config',required=True)
    pl=sub.add_parser('plan');pl.add_argument('--config',required=True);pl.add_argument('--manifest',required=True);pl.add_argument('--output',required=True)
    rn=sub.add_parser('run');rn.add_argument('--plan',required=True);rn.add_argument('--local',action='store_true')
    v=sub.add_parser('validate');v.add_argument('--product',required=True)
    a=p.parse_args()
    if a.action=='doctor':doctor(config(a.config))
    elif a.action=='plan':plan(a.manifest,config(a.config),a.output)
    elif a.action=='run':return run(a.plan,a.local)
    else:
        issues=validate(a.product);print(json.dumps({'status':'REVIEW' if issues else 'ENGINEERING_PASS','issues':issues},indent=2));return 2 if issues else 0
