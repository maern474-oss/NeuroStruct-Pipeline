#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manifest-based visual QC export v0.1.0.  Python 3.9+; numpy + matplotlib.
This is a local montage exporter, NOT FSQC/ENIGMA's validated rating software.
No automated scientific PASS. Optional numerical QC is an external file.
References: FreeSurfer CoordinateSystems; Bedford et al. cortical QC in autism;
ENIGMA internal/external cortical QC. Source volumes and surfaces are never written.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
import shutil
import argparse, csv, datetime, gzip, hashlib, io, json, re, shlex, struct, subprocess, sys, time, traceback, zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

VERSION='0.1.0'
from .common import read_products, new_output
REF_FIELDS=['Product_Name','Product_Path','Site','Visit','Subject_ID','DK68_valid_thickness','LH_PreFix_Euler','RH_PreFix_Euler','Log_Max_Defect_Vertices','Log_Large_Defect_Warnings','Log_Topology_Failure_Warnings','LH_White_Euler','RH_White_Euler','DK68_missing_regions','QC_priority_flags','handover_status']
REQUIRED=['mri/orig.mgz','mri/T1.mgz','mri/brainmask.mgz','mri/aparc+aseg.mgz','surf/lh.white','surf/rh.white','surf/lh.pial','surf/rh.pial','label/lh.aparc.annot','label/rh.aparc.annot']
PLANES=('Sagittal','Coronal','Axial')
FRACTIONS=(.12,.27,.42,.58,.73,.88)


def reference(paths):
    result={}
    for path in paths:
        with open(path,encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                key=str(Path(row['Product_Path']).resolve())
                if key in result: raise ValueError('Duplicate QC path: '+key)
                result[key]=row
    return result


def write_csv(path, rows, fields=None):
    fields=fields or list(dict.fromkeys(k for r in rows for k in r))
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)


def stamp():
    return datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+str(os.getpid())


def number(v, default=0):
    try: return float(v)
    except (ValueError,TypeError): return default


def discover(manifest,qc_paths):
    ref=reference(qc_paths); tasks=[]; groups=Counter()
    for row in read_products(manifest):
        group=row['dataset']; p=Path(row['path']); groups[group]+=1
        tasks.append(dict(key=group+'__'+p.name, group=group, site=row['site'], uid=row['subject_id'], visit=row['visit'], name=p.name, path=str(p), historical_qc=ref.get(str(p),{})))
    if len({t['key'] for t in tasks})!=len(tasks): raise ValueError('Ambiguous QC output key; choose distinct dataset/product names')
    for t in tasks:
        q=t['historical_qc']
        for field,key in [('Dataset','group'),('Site','site'),('Subject_ID','uid'),('Visit','visit'),('Product_Name','name')]:
            if q.get(field) not in (None,'',t[key]): raise ValueError('QC metadata disagrees with manifest: '+t['key']+' '+field)
    return tasks,[dict(group=k,status='OK',count=v) for k,v in sorted(groups.items())]


def pilot(tasks,n):
    # deterministic mix of extreme and comparatively low warning, both phases and special.
    groups=defaultdict(list)
    for t in tasks: groups[t['group']].append(t)
    selected=[]; keys=set()
    def add(t):
        if t['key'] not in keys and len(selected)<n: selected.append(t);keys.add(t['key'])
    for group,ts in groups.items():
        with_qc=[t for t in ts if t['historical_qc']]
        if with_qc:
            rank=lambda t:(number(t['historical_qc'].get('Log_Topology_Failure_Warnings')), -min(number(t['historical_qc'].get('LH_PreFix_Euler')),number(t['historical_qc'].get('RH_PreFix_Euler'))),number(t['historical_qc'].get('Log_Max_Defect_Vertices')))
            ranked=sorted(with_qc,key=rank,reverse=True)
            for t in ranked[:3]:add(t)
            for t in ranked[-3:]:add(t)
        else:
            for site in sorted({t['site'] for t in ts}):add(next(t for t in ts if t['site']==site))
    for i in range(len(tasks)):
        if len(selected)>=n:break
        add(tasks[(i*max(1,len(tasks)//max(1,n))+i//max(1,n))%len(tasks)])
    for t in tasks:
        if len(selected)>=n:break
        add(t)
    return selected


def imports():
    global np, plt, LineCollection, PolyCollection, ListedColormap
    import numpy as np
    import matplotlib
    matplotlib.use('Agg',force=True)
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    from matplotlib.colors import ListedColormap


def mgh(path):
    # FreeSurfer MGH v1, single frame. Scanner affine and tkregister affine are distinct.
    with (gzip.open(path,'rb') if str(path).endswith('.mgz') else open(path,'rb')) as f:
        h=f.read(284)
        if len(h)!=284: raise ValueError('short MGH header: '+str(path))
        ver,w,hgt,d,nframe,typ,dof=struct.unpack('>7i',h[:28]);good=struct.unpack('>h',h[28:30])[0]
        if ver!=1 or nframe!=1 or min(w,hgt,d)<=0 or max(w,hgt,d)>1024 or not good:
            raise ValueError('unsupported or invalid MGH geometry: '+str(path))
        if typ not in (0,1,3,4):raise ValueError('unsupported MGH type %d'%typ)
        floats=np.array(struct.unpack('>15f',h[30:90]),dtype=float)
        delta=floats[:3];mdc=floats[3:12].reshape(3,3).T;center=floats[12:15]
        if not np.all(np.isfinite(floats)) or np.any(delta<=0) or abs(np.linalg.det(mdc))<.5: raise ValueError('invalid RAS geometry')
        dims=np.array([w,hgt,d]);aff=np.eye(4);aff[:3,:3]=mdc*delta;aff[:3,3]=center-aff[:3,:3]@(dims/2)
        tkr=np.array([[-delta[0],0,0,w*delta[0]/2],[0,0,delta[2],-d*delta[2]/2],[0,-delta[1],0,hgt*delta[1]/2],[0,0,0,1.]])
        dtype=np.dtype({0:'u1',1:'>i4',3:'>f4',4:'>i2'}[typ]);expected=int(np.prod(dims))*dtype.itemsize
        raw=f.read(expected)
        if len(raw)!=expected:raise ValueError('truncated MGH data '+str(path))
        arr=np.frombuffer(raw,dtype=dtype).reshape(tuple(dims),order='F')
    return arr,aff,tkr


def mesh(path):
    with open(path,'rb') as f:
        if f.read(3)!=b'\xff\xff\xfe':raise ValueError('not FreeSurfer triangular surface '+str(path))
        for _ in range(2):
            if not f.readline(4096).endswith(b'\n'):raise ValueError('invalid surface header')
        n,m=struct.unpack('>2i',f.read(8))
        if not 0<n<2000000 or not 0<m<4000000:raise ValueError('invalid mesh size')
        v=np.frombuffer(f.read(n*12),dtype='>f4').astype(np.float32).reshape(n,3)
        faces=np.frombuffer(f.read(m*12),dtype='>i4').astype(np.int32).reshape(m,3)
        if not np.isfinite(v).all() or faces.min()<0 or faces.max()>=n:raise ValueError('invalid mesh')
    return v,faces


def annot(path,n):
    # Vertex annotation values encode R+256G+65536B; no label-index guessing.
    with open(path,'rb') as f:
        count=struct.unpack('>i',f.read(4))[0]
        if count!=n:raise ValueError('annotation / mesh vertex count mismatch')
        records=np.frombuffer(f.read(8*n),dtype='>i4').astype(np.int64).reshape(n,2)
    if not np.array_equal(np.sort(records[:,0]),np.arange(n)):raise ValueError('annotation vertex index mismatch')
    codes=np.zeros(n,dtype=np.int64);codes[records[:,0]]=records[:,1]
    if np.any(codes<0) or np.any(codes>0xffffff):raise ValueError('unexpected annotation RGB code')
    colors=np.stack((codes&255,(codes>>8)&255,(codes>>16)&255),axis=1).astype(np.float32)/255
    colors[codes==0]=.22
    return colors


def same_grid(a,b):
    return a[0].shape==b[0].shape and np.allclose(a[1],b[1],atol=1e-3,rtol=0)


def canonical(vol):
    # Reorder/flip voxel axes, never interpolate. For oblique scans this is nearest anatomical orientation.
    from itertools import permutations
    arr,aff,tkr=vol
    unit=aff[:3,:3]/np.linalg.norm(aff[:3,:3],axis=0)
    order=max(permutations(range(3)),key=lambda p:sum(abs(unit[i,p[i]]) for i in range(3)))
    sign=[1 if unit[i,order[i]]>0 else -1 for i in range(3)]
    native_to_display=np.eye(4);native_to_display[:3,:]=0
    result=arr.transpose(order)
    for i,j in enumerate(order):
        native_to_display[i,j]=sign[i]
        if sign[i]<0: result=np.flip(result,axis=i);native_to_display[i,3]=arr.shape[j]-1
    spacing=np.linalg.norm(aff[:3,:3],axis=0)[list(order)]
    oblique=max(float(np.degrees(np.arccos(np.clip(abs(unit[i,order[i]]),0,1)))) for i in range(3))
    return result,native_to_display,spacing,oblique


def transformed(vertices,matrix):return vertices@matrix[:3,:3].T+matrix[:3,3]


def bounds(arr):
    # Robust display range, independent of a potentially incorrect brain mask.
    sample=arr[::3,::3,::3];sample=sample[np.isfinite(sample)&(sample>0)]
    if not len(sample):raise ValueError('no positive image intensity')
    return 0.,float(np.percentile(sample,99.5))


def bbox(arr):
    mask=np.isfinite(arr)&(arr>0)
    bb=[]
    for axis in range(3):
        idx=np.flatnonzero(mask.any(axis=tuple(i for i in range(3) if i!=axis)))
        if not len(idx):raise ValueError('empty volume')
        bb.append((int(idx[0]),int(idx[-1])))
    return bb


def slice2(arr,axis,idx):return np.take(arr,int(idx),axis=axis).T


def cut_segments(tri,axis,pos):
    # Exact mesh/plane intersections, not a projection of nearby vertices.
    z=tri[:,:,axis]; d=z-pos
    selected=(d.min(axis=1)<0)&(d.max(axis=1)>0)
    v=tri[selected];d=d[selected]
    if not len(v):return np.empty((0,2,2))
    a,b=np.where((d*np.roll(d,-1,axis=1))<0)
    if len(a)!=2*len(v) or not np.all(np.bincount(a,minlength=len(v))==2):raise ValueError('unexpected degenerate plane intersections')
    c=(b+1)%3;ratio=d[a,b]/(d[a,b]-d[a,c]);pts=v[a,b]+ratio[:,None]*(v[a,c]-v[a,b]);axes=[j for j in range(3) if j!=axis]
    return pts[:,axes].reshape(-1,2,2)


def image(ax,arr,axis,idx,spacing,scale,title):
    axes=[i for i in range(3) if i!=axis];ax.imshow(slice2(arr,axis,idx),origin='lower',cmap='gray',vmin=scale[0],vmax=scale[1],interpolation='nearest',aspect=spacing[axes[1]]/spacing[axes[0]])
    ax.set_title(title,fontsize=9,color='white',pad=3);ax.set_axis_off()
    ax.text(.015,.025,('P' if axis==0 else 'L'),transform=ax.transAxes,color='white',fontsize=7);ax.text(.985,.025,('A' if axis==0 else 'R'),ha='right',transform=ax.transAxes,color='white',fontsize=7)


def save(fig,p):
    # Lossless PNG for cortical boundary details.
    fig.savefig(p,dpi=130,facecolor='#101216',bbox_inches=None,pad_inches=0);plt.close(fig)


def montage(title,rows,cols,w=2.5,h=2.5):
    fig,axes=plt.subplots(rows,cols,figsize=(cols*w,rows*h+0.7),squeeze=False,facecolor='#101216')
    fig.suptitle(title,color='white',fontsize=12,y=.985);fig.subplots_adjust(left=.005,right=.995,bottom=.01,top=.93,wspace=.025,hspace=.10)
    for ax in axes.flat:ax.set_axis_off()
    return fig,axes


def surface_montage(t1,orig,meshes,out,name):
    arr,transform,sp,oblique=canonical(t1);scale=bounds(arr)
    # Surfaces use orig.mgz tkregister RAS. Map to T1 voxels through scanner RAS.
    m=transform@np.linalg.inv(t1[1])@orig[1]@np.linalg.inv(orig[2])
    vs=[transformed(v,m) for v,f in meshes];tris=[v[f] for v,(_,f) in zip(vs,meshes)]
    allv=np.vstack(vs);lo=allv.min(0);hi=allv.max(0)
    if np.any(lo< -2) or np.any(hi>np.array(arr.shape)+1):raise ValueError('surface coordinates outside T1 grid; inspect geometry')
    fig,axs=montage(name+' | T1.mgz | yellow = white; red = pial | nearest anatomical planes',3,6)
    cutcounts=[]
    for axis in range(3):
        inds=np.unique(np.clip(np.rint(lo[axis]+np.array(FRACTIONS)*(hi[axis]-lo[axis])).astype(int),0,arr.shape[axis]-1))
        if len(inds)!=6:raise ValueError('insufficient distinct surface slices')
        for col,idx in enumerate(inds):
            ax=axs[axis,col];image(ax,arr,axis,idx,sp,scale,'%s %d'%(PLANES[axis],idx)); counts=[]
            for i,tri in enumerate(tris):
                seg=cut_segments(tri,axis,float(idx)+0.00013);counts.append(len(seg))
                if len(seg):ax.add_collection(LineCollection(seg,colors=('#ffdf48' if i%2==0 else '#ff5050'),linewidths=.55,alpha=.95))
            cutcounts.append([axis,int(idx),counts])
    if not all(sum(c[2][i] for c in cutcounts)>0 for i in range(4)):raise ValueError('one or more surfaces do not intersect displayed slices')
    save(fig,out/'01_surface_boundaries.png')
    return {'surface_slices':cutcounts,'T1_obliquity_degrees':oblique,'T1_shape':list(t1[0].shape),'orig_shape':list(orig[0].shape),'orig_to_T1_same_grid':same_grid(orig,t1),'surface_transform':m.tolist()}


def volume_montage(t1,orig,mask,parc,out,name):
    t,_,sp,_=canonical(t1);o,_,osp,_=canonical(orig);scale=bounds(t);oscale=bounds(o)
    mask_good=same_grid(t1,mask);parc_good=same_grid(t1,parc)
    if mask_good:b,_,_,_=canonical(mask)
    if parc_good:p,_,_,_=canonical(parc)
    tbb=bbox(t);obb=bbox(o)
    # Three slices per orientation in each original/brainmask/DK label section.
    fig,axs=montage(name+' | orig (converted input) / brainmask boundary / aparc+aseg labels',3,9,w=2.05,h=2.25)
    labels=np.unique(p) if parc_good else np.array([]);labels=labels[labels>0]
    lut={int(k):np.array([((int(k)*71+37)%211+40)/255,((int(k)*131+53)%211+40)/255,((int(k)*181+17)%211+40)/255]) for k in labels}
    for axis in range(3):
        for c,frac in enumerate((.26,.5,.74)):
            idx=int(round(obb[axis][0]+frac*(obb[axis][1]-obb[axis][0])));image(axs[axis,c],o,axis,idx,osp,oscale,'orig %s %d'%(PLANES[axis],idx))
            idx=int(round(tbb[axis][0]+frac*(tbb[axis][1]-tbb[axis][0])))
            for start,good,label in ((3,mask_good,'mask'),(6,parc_good,'DK/aseg')):
                ax=axs[axis,start+c];image(ax,t,axis,idx,sp,scale,'%s %s %d'%(label,PLANES[axis],idx))
                if not good:ax.text(.5,.5,'GRID MISMATCH',ha='center',color='red',transform=ax.transAxes);continue
                if start==3:
                    data=slice2(b,axis,idx)>0
                    if data.any() and not data.all():ax.contour(data.astype(float),levels=[.5],colors=['#6ef5b5'],linewidths=.75)
                    else:ax.text(.5,.05,'EMPTY / FULL MASK SLICE',ha='center',color='orange',transform=ax.transAxes,fontsize=7)
                else:
                    lab=slice2(p,axis,idx);rgba=np.zeros(lab.shape+(4,),dtype=np.float32)
                    for k in np.unique(lab):
                        if k>0:rgba[lab==k,:3]=lut[int(k)];rgba[lab==k,3]=.30
                    axes=[j for j in range(3) if j!=axis];ax.imshow(rgba,origin='lower',interpolation='nearest',aspect=sp[axes[1]]/sp[axes[0]])
    save(fig,out/'02_input_mask_parcellation.png')
    return {'brainmask_same_grid':mask_good,'aparc_aseg_same_grid':parc_good,'parcellation_colors':'deterministic display colors, not official LUT','orig_display':'FreeSurfer converted orig.mgz, not native NIfTI'}


def external_montage(path,meshes,out,name):
    fig,axs=montage(name+' | native DK annotation | pial surface, lateral & medial',2,2,w=4.3,h=3.8)
    meta={}
    for row,hemi in enumerate(('lh','rh')):
        v,f=meshes[row*2+1];colors=annot(path/'label'/('%s.aparc.annot'%hemi),len(v))
        # Native pial mesh. Orthographic projection, painter depth sort, flat shaded true annotation RGB.
        facecolors=colors[f[:,0]];tri=v[f];norm=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);norm/=np.maximum(np.linalg.norm(norm,axis=1)[:,None],1e-10)
        for col,view in enumerate(('lateral','medial')):
            ax=axs[row,col];side=(-1 if hemi=='lh' else 1)*(1 if view=='lateral' else -1)
            xy=tri[:,:,[1,2]].copy();xy[:,:,0]*=side
            depth=tri[:,:,0].mean(axis=1)*side;order=np.argsort(depth)
            shade=.60+.40*np.abs(norm[:,0]);rgb=np.clip(facecolors*shade[:,None],0,1)
            coll=PolyCollection(xy[order],facecolors=rgb[order],edgecolors='none',antialiased=False);ax.add_collection(coll);ax.autoscale_view();ax.set_aspect('equal');ax.set_title(hemi.upper()+' '+view,color='white');ax.set_axis_off()
        meta[hemi]={'vertices':len(v),'faces':len(f),'distinct_annotation_colors':int(len(np.unique(colors,axis=0)))}
    save(fig,out/'03_DK_external.png');return meta


def one(task,outroot):
    imports();p=Path(task['path']);out=Path(outroot)/'images'/task['key'];out.mkdir(parents=True,exist_ok=False)
    row={k:v for k,v in task.items() if k!='historical_qc'};start=time.monotonic();errors=[];meta={};files={}
    for rel in REQUIRED+['scripts/recon-all.done','scripts/recon-all.log','scripts/IsRunning.lh+rh']:
        q=p/rel
        files[rel]={'exists':q.is_file(),'bytes':q.stat().st_size if q.is_file() else None,'mtime_ns':q.stat().st_mtime_ns if q.is_file() else None}
    missing=[rel for rel in REQUIRED if not files[rel]['exists']];errors.extend('missing '+x for x in missing)
    # Do not generate QC of a currently active reconstruction.
    locks=list((p/'scripts').glob('IsRunning*'))
    if locks:errors.append('RUNNING_LOCK_PRESENT')
    if not files['scripts/recon-all.done']['exists']:errors.append('DONE_MARKER_MISSING')
    if not locks:
        try:
            t1=mgh(p/'mri/T1.mgz');orig=mgh(p/'mri/orig.mgz')
        except Exception as e:t1=orig=None;errors.append('T1/orig: '+str(e))
        meshes=None
        try:meshes=[mesh(p/'surf'/(h+'.'+s)) for h in ('lh','rh') for s in ('white','pial')]
        except Exception as e:errors.append('mesh: '+str(e))
        if t1 is not None and meshes is not None:
            try:meta['surface']=surface_montage(t1,orig,meshes,out,task['name'])
            except Exception as e:errors.append('surface montage: '+str(e));plt.close('all')
        if t1 is not None:
            try:
                mask=mgh(p/'mri/brainmask.mgz');parc=mgh(p/'mri/aparc+aseg.mgz');meta['volume']=volume_montage(t1,orig,mask,parc,out,task['name'])
                if not meta['volume']['brainmask_same_grid'] or not meta['volume']['aparc_aseg_same_grid']:errors.append('VOLUME_GRID_MISMATCH')
            except Exception as e:errors.append('volume montage: '+str(e));plt.close('all')
        if meshes is not None:
            try:meta['external']=external_montage(p,meshes,out,task['name'])
            except Exception as e:errors.append('external montage: '+str(e));plt.close('all')
    # Record changes during read: a result is not considered stable if any source changed.
    for rel,old in files.items():
        q=p/rel
        if old['exists'] != q.is_file() or (q.is_file() and (q.stat().st_size!=old['bytes'] or q.stat().st_mtime_ns!=old['mtime_ns'])):errors.append('SOURCE_CHANGED '+rel)
    imgs=sorted(x.name for x in out.glob('*.png'))
    row.update({'export_status':'IMAGES_READY' if len(imgs)==3 and not errors else ('PARTIAL_REVIEW' if imgs else 'NO_IMAGES'),'image_count':len(imgs),'visual_rating':'NOT_PERFORMED','errors':' | '.join(errors),'seconds':round(time.monotonic()-start,2),'historical_qc_source':'External QC table; exact path match, current content not hash verified' if task['historical_qc'] else 'NOT_AVAILABLE'})
    row.update({k:task['historical_qc'].get(k,'') for k in REF_FIELDS if k not in ('Product_Name','Product_Path','Site','Visit','Subject_ID')})
    (out/'evidence.json').write_text(json.dumps({'task':task,'source_files':files,'rendering':meta,'images':imgs,'errors':errors,'export_status':row['export_status'],'visual_rating':'NOT_PERFORMED'},ensure_ascii=False,indent=2),encoding='utf-8')
    return row


def package(run,rows,chunk_size):
    groups=defaultdict(list)
    for r in rows:groups[(r['group'],r['site'])].append(r)
    packs=run/'return_zips';packs.mkdir(exist_ok=True);index=[]
    for (group,site),rs in sorted(groups.items()):
        for i in range(0,len(rs),chunk_size):
            batch=rs[i:i+chunk_size];safe=re.sub(r'[^A-Za-z0-9_.-]','_',site);name=f'{group}_{safe}_{i//chunk_size+1:03d}.zip';target=packs/name
            tmp=target.with_suffix('.tmp');folder=run/'batch_tables';folder.mkdir(exist_ok=True);table=folder/(name+'.csv');write_csv(table,batch)
            ratings=folder/(name+'.ratings.csv');write_csv(ratings,[{**{k:r[k] for k in ('key','group','site','uid','visit','export_status')},'raw_input_rating':'','skullstrip_rating':'','white_rating':'','pial_rating':'','DK_rating':'','overall_visual_rating':'NOT_PERFORMED','affected_region':'','notes':'','reviewer':''} for r in batch]);
            with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
                z.write(table,'MANIFEST.csv');z.write(ratings,'RATINGS.csv');z.write(run/'RUN_METADATA.json','RUN_METADATA.json')
                for r in batch:
                    for f in sorted((run/'images'/r['key']).glob('*')):
                        if f.is_file():z.write(f,str(f.relative_to(run)))
            with zipfile.ZipFile(tmp) as z:
                if z.testzip() is not None:raise RuntimeError('ZIP CRC failed: '+name)
            tmp.replace(target);index.append({'zip':name,'group':group,'site':site,'n':len(batch),'bytes':target.stat().st_size})
    write_csv(run/'ZIP_INDEX.csv',index)


def execute(run,tasks,roots,args):
    imports();run.mkdir(parents=True,exist_ok=True)
    meta={'version':VERSION,'manifest':str(args.manifest),'scope':args.mode,'discovered_roots':roots,'task_count':len(tasks),'workers':args.workers,'job_id':os.environ.get('SLURM_JOB_ID'),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'numerical_QC':'External QC table, exact path match only; not current recomputation','scientific_QC':'not performed; montage coverage limited; human confirmation required','planes':'6 per anatomical axis, native nearest-axis, no interpolation','dependencies':{'python':sys.version,'numpy':np.__version__,'matplotlib':__import__('matplotlib').__version__}}
    (run/'RUN_METADATA.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
    write_csv(run/'TASKS.csv',[{k:v for k,v in t.items() if k!='historical_qc'} for t in tasks]);rows=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(one,t,str(run)):t for t in tasks}
        for f in as_completed(futures):
            task=futures[f]
            try:r=f.result()
            except Exception as e:r={**{k:v for k,v in task.items() if k!='historical_qc'},'export_status':'WORKER_ERROR','image_count':0,'visual_rating':'NOT_PERFORMED','errors':str(e)}
            rows.append(r);write_csv(run/'SUMMARY.csv',sorted(rows,key=lambda x:x['key']))
            count=Counter(x['export_status'] for x in rows);print(f'[{len(rows)}/{len(tasks)}] {r["key"]} {r["export_status"]} | {dict(count)}',flush=True)
    rows.sort(key=lambda x:x['key']);package(run,rows,args.chunk)
    if args.mode=='pilot':
        target=run/'PILOT_RETURN.zip';tmp=target.with_suffix('.tmp')
        ratings=run/'PILOT_RATINGS.csv';write_csv(ratings,[{**{k:r[k] for k in ('key','group','site','uid','visit','export_status')},'raw_input_rating':'','skullstrip_rating':'','white_rating':'','pial_rating':'','DK_rating':'','overall_visual_rating':'NOT_PERFORMED','affected_region':'','notes':'','reviewer':''} for r in rows])
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
            for name in ('RUN_METADATA.json','TASKS.csv','SUMMARY.csv','PILOT_RATINGS.csv','ZIP_INDEX.csv'):z.write(run/name,name)
            for r in rows:
                for f in sorted((run/'images'/r['key']).glob('*')):
                    if f.is_file():z.write(f,str(f.relative_to(run)))
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:raise RuntimeError('pilot ZIP CRC failed')
        tmp.replace(target);print('PILOT_RETURN:',target,flush=True)
    print('SUMMARY:',run/'SUMMARY.csv','\nZIP_INDEX:',run/'ZIP_INDEX.csv','\nRETURN:',run/'return_zips',flush=True)
    return 0 if all(r['export_status']=='IMAGES_READY' for r in rows) else 2


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--manifest',required=True);ap.add_argument('--output');ap.add_argument('--qc-csv',action='append',default=[])
    ap.add_argument('--mode',choices=('pilot','all'),default='pilot');ap.add_argument('--pilot-n',type=int,default=20);ap.add_argument('--workers',type=int,default=4);ap.add_argument('--chunk',type=int,default=25);ap.add_argument('--list',action='store_true');ap.add_argument('--local',action='store_true',help='explicit permission for local workstation execution')
    args=ap.parse_args()
    if min(args.workers,args.chunk,args.pilot_n)<1:ap.error('positive counts required')
    tasks,roots=discover(args.manifest,args.qc_csv)
    if args.mode=='pilot':tasks=pilot(tasks,args.pilot_n)
    print('Selected:',len(tasks),flush=True)
    if args.list:return 0
    if not args.output:ap.error('--output required')
    if not os.environ.get('SLURM_JOB_ID') and not args.local:ap.error('Use sbatch from E-Shell or --local on a workstation')
    if hasattr(os,'sched_getaffinity') and args.workers>len(os.sched_getaffinity(0)):ap.error('workers exceed visible CPU affinity')
    run=new_output(args.output,[Path(r['path']) for r in read_products(args.manifest)]);shutil.copyfile(args.manifest,run/'PRODUCTS.csv')
    return execute(run,tasks,roots,args)

if __name__=='__main__':sys.exit(main())
