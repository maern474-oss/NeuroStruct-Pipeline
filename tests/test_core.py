import csv,gzip,io,json,struct,subprocess,sys,tarfile,zipfile
from pathlib import Path
import pytest
from neurostruct.common import read_products,new_output
from neurostruct.ingest import extract
from neurostruct.extract_stats import DK
from neurostruct.recon import validate,plan
from neurostruct.scans import nifti_header


def csv_write(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def make_product(p,missing=False,duplicate=False,bad=False):
    for d in ('stats','scripts','mri','surf','label'):(p/d).mkdir(parents=True,exist_ok=True)
    for h in ('lh','rh'):
        header='# subjectname '+p.name+'\n# Measure Cortex, MeanThickness, Mean Thickness, 2.345, mm\n# ColHeaders StructName NumVert SurfArea GrayVol ThickAvg ThickStd MeanCurv GausCurv FoldInd CurvInd\n'
        lines=[r+' 100 111 222 2.345 0.2 0.1 0.02 2 3' for r in DK if not(missing and h=='lh' and r=='entorhinal')]
        if duplicate and h=='rh':lines.append(lines[0])
        if bad and h=='lh':lines[0]=lines[0].replace('2.345','nan');lines[1]=lines[1].replace('2.345','-1.25')
        (p/'stats'/f'{h}.aparc.stats').write_text(header+'\n'.join(lines)+'\n')
        for suffix in ('white','pial'):(p/'surf'/f'{h}.{suffix}').write_bytes(b'\xff\xff\xfecreate\n\n'+struct.pack('>2i',3,1)+bytes(48))
        (p/'surf'/f'{h}.thickness').write_bytes(b'x');(p/'label'/f'{h}.aparc.annot').write_bytes(b'x')
    for f in ('orig','T1','brainmask','brain','wm','aseg','aparc+aseg'):
        with gzip.open(p/'mri'/f'{f}.mgz','wb') as g:g.write(struct.pack('>7i',1,1,1,1,1,0,0)+bytes(257))
    (p/'scripts/recon-all.done').touch();(p/'scripts/recon-all.cmd').write_text('recon-all -s '+p.name+' -i /tmp/a.nii.gz -i /tmp/b.nii.gz -all\n')
    (p/'scripts/recon-all.log').write_text('freesurfer-linux-centos8_x86_64-7.4.1-20230613-7eb8460\norig.nofix lheno = -42, rheno = -24\norig.nofix lhholes = 22, rhholes = 13\n#@#%# recon-all-run-time-hours 2.963\nrecon-all finished without error\n')
    (p/'stats/aseg.stats').write_text('# Measure EstimatedTotalIntraCranialVol, eTIV, Estimated Total IntraCranial Volume, 1234567, mm^3\n# ColHeaders Index SegId NVoxels Volume_mm3 StructName normMean\n1 17 123 456.7 Left-Hippocampus 50.1\n')
    (p/'stats/custom.stats').write_text('# TableCol 1 ColHeader StructName\n# TableCol 2 ColHeader SomeValue\n# TableCol 2 Units '+('cm' if bad else 'mm')+'\nregion 3.14\n')
    (p/'stats/lh.curv.stats').write_text('unrecognized curvature record\n')
    return p

def run_cli(*args):
    return subprocess.run([sys.executable,'-m','neurostruct.cli',*map(str,args)],check=True,capture_output=True,text=True)

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def test_export_and_join(tmp_path):
    cases=[]
    for i,(dataset,miss,dup,bad) in enumerate([('A',False,False,False),('A',True,False,False),('A',False,True,False),('B',False,False,True),('B',False,False,False),('C',False,False,False),('C',True,False,False)]):
        p=make_product(tmp_path/'sources'/f'sub-test{i:02}',miss,dup,bad);cases.append(dict(dataset=dataset,site='SITE',subject_id=f'{i:05}',visit='single',path=str(p)))
    manifest=tmp_path/'products.csv';csv_write(manifest,cases);out=tmp_path/'export'
    run_cli('stats','--manifest',manifest,'--output',out,'--workers','2')
    a=read(out/'A/DK68_Thickness.csv');assert len(a)==3 and len([k for k in a[0] if k.startswith('DK68__')])==68
    assert a[1]['Subject_ID']=='00001' and a[1]['DK68__lh__entorhinal__ThickAvg']=='NA'
    assert a[2]['DK68__rh__bankssts__ThickAvg']=='NA'
    b=read(out/'B/DK68_Thickness.csv');assert b[0]['DK68__lh__bankssts__ThickAvg']=='NA' and b[0]['DK68__lh__caudalanteriorcingulate__ThickAvg']=='-1.25'
    assert len([k for k in read(out/'A/DK68_All_Metrics.csv')[0] if k.startswith('DK68__')])==612
    q=read(out/'A/QC_Report.csv');assert q[0]['LH_PreFix_Euler']=='-42' and q[0]['Input_T1_Count']=='2'
    assert all(r['Other__custom.stats__region__SomeValue']=='NA' for r in read(out/'B/Master_All.csv'))
    with zipfile.ZipFile(out/'Raw_Stats.zip') as z:assert z.testzip() is None and z.read('A/sub-test00/lh.curv.stats')==b'unrecognized curvature record\n'
    assert all(r['Status']=='PASS' for r in read(out/'Validation.csv'))
    assert len(read(out/'C/DK68_Thickness.csv'))==2
    run_cli('screen','--qc',out/'A/QC_Report.csv','--thickness',out/'A/DK68_Thickness.csv','--output',tmp_path/'screen.csv')
    assert read(tmp_path/'screen.csv')[1]['screen_status']=='REVIEW'
    ph=tmp_path/'phenotype.csv';csv_write(ph,[dict(dataset='A',site='SITE',subject_id='00000',visit='single',diagnosis='TD')]);run_cli('database','--metrics',out/'A/DK68_Thickness.csv','--phenotype',ph,'--output',tmp_path/'join.csv');r=read(tmp_path/'join.csv');assert len(r)==3 and r[0]['phenotype_match']=='MATCHED' and r[1]['phenotype_match']=='UNMATCHED'
    assert not validate(cases[0]['path']);assert any('lh_invalid_DK' in x for x in validate(cases[1]['path']))
    with pytest.raises(FileExistsError):new_output(out,[])

def test_manifest_collision(tmp_path):
    p=tmp_path/'source'/'p';p.mkdir(parents=True);f=tmp_path/'products.csv';r=dict(dataset='D',site='S',subject_id='0001',visit='1',path=str(p));csv_write(f,[r,r]);
    with pytest.raises(ValueError):read_products(f)
    with pytest.raises(ValueError):new_output(p/'results',[p])

def test_safe_archive(tmp_path):
    src=tmp_path/'ok.zip'
    with zipfile.ZipFile(src,'w') as z:z.writestr('scan/file.nii','abc')
    extract(src,tmp_path/'new',100);assert (tmp_path/'new/data/scan/file.nii').read_text()=='abc'
    src=tmp_path/'bad.zip'
    with zipfile.ZipFile(src,'w') as z:z.writestr('../escape','bad')
    with pytest.raises(ValueError):extract(src,tmp_path/'bad',100)
    assert not (tmp_path/'escape').exists()

def test_header_and_plan(tmp_path):
    p=tmp_path/'scan.nii.gz';h=bytearray(352);struct.pack_into('<i',h,0,348);struct.pack_into('<8h',h,40,3,20,21,22,1,1,1,1);struct.pack_into('<8f',h,76,1,1,.9,.8,0,0,0,0);h[344:348]=b'n+1\0'
    with gzip.open(p,'wb') as f:f.write(h)
    assert nifti_header(p)['shape']=='20x21x22'
    f=tmp_path/'tasks.csv';csv_write(f,[dict(product_id='p1',dataset='D',site='S',subject_id='0001',visit='V',expected_t1=1,t1_paths_json=json.dumps([str(p),str(p)]))]);c={'freesurfer_home':str(tmp_path/'fs'),'fsaverage':str(tmp_path/'template')};plan(f,c,tmp_path/'plan');assert len(json.loads((tmp_path/'plan/PLAN.json').read_text())['tasks'][0]['inputs'])==1

def test_mesh_geometry():
    import numpy as np
    from neurostruct import visual_qc as v
    v.imports();tri=np.array([[[0.,0.,-1.],[2.,0.,1.],[0.,2.,1.]]]);segments=v.cut_segments(tri,2,0)
    assert segments.shape==(1,2,2);assert {tuple(a) for a in segments[0]}=={(1.,0.),(0.,1.)}
    arr=np.arange(24).reshape(2,3,4);aff=np.diag([-1.,1.,1.,1.]);x,m,sp,obl=v.canonical((arr,aff,np.eye(4)));assert np.array_equal(x,arr[::-1,:,:]) and obl==0


def test_csv_malformed(tmp_path):
    from neurostruct.common import read_csv
    f=tmp_path/'bad.csv'
    for content in ('a,a\n1,2\n','a,b\n1\n','a,b\n1,2,3\n'):
        f.write_text(content)
        with pytest.raises(ValueError):read_csv(f,['a'])

def test_qc_identity_mismatch(tmp_path):
    from neurostruct.visual_qc import discover
    p=tmp_path/'product';p.mkdir();m=tmp_path/'products.csv';q=tmp_path/'qc.csv'
    csv_write(m,[dict(dataset='D',site='S',subject_id='001',visit='V',path=str(p))])
    csv_write(q,[dict(Product_Path=str(p),Subject_ID='002')])
    with pytest.raises(ValueError,match='disagrees'):discover(m,[q])

def test_validate_missing_aseg(tmp_path):
    p=make_product(tmp_path/'p');assert not validate(p)
    (p/'mri/aseg.mgz').unlink();assert 'missing_or_empty:mri/aseg.mgz' in validate(p)

def test_database_rejects_already_linked(tmp_path):
    m=tmp_path/'m.csv';q=tmp_path/'p.csv'
    csv_write(m,[dict(Dataset='D',Site='S',Subject_ID='001',Visit='V',Product_Name='p',Product_Path='p',research_decision='PASS')])
    csv_write(q,[dict(dataset='D',site='S',subject_id='001',visit='V')])
    r=subprocess.run([sys.executable,'-m','neurostruct.cli','database','--metrics',str(m),'--phenotype',str(q),'--output',str(tmp_path/'out.csv')],capture_output=True,text=True)
    assert r.returncode!=0 and 'already exist' in r.stderr and not (tmp_path/'out.csv').exists()


def test_visual_qc_end_to_end(tmp_path):
    import numpy as np
    p=tmp_path/'source'/'synthetic';p.mkdir(parents=True)
    for d in ('mri','surf','label','scripts'):(p/d).mkdir()
    n=32; xyz=np.indices((n,n,n));r=np.sqrt(((xyz-15.5)**2).sum(axis=0));intensity=np.where(r<14,100+np.maximum(0,14-r)*4,0).astype(np.uint8)
    mask=np.where(r<12,100,0).astype(np.uint8);parc=np.where(r<12,1+ (xyz[0]>15),0).astype(np.uint8)
    def mgh(path,array):
        hdr=struct.pack('>7i',1,n,n,n,1,0,0)+struct.pack('>h',1)+struct.pack('>15f',1,1,1,1,0,0,0,1,0,0,0,1,0,0,0)
        with gzip.open(path,'wb') as f:f.write(hdr.ljust(284,b'\0')+array.tobytes(order='F'))
    for name,arr in [('T1',intensity),('orig',intensity),('brainmask',mask),('aparc+aseg',parc)]:mgh(p/'mri'/f'{name}.mgz',arr)
    vertices=np.array([[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],float)
    faces=np.array([[0,2,4],[2,1,4],[1,3,4],[3,0,4],[0,5,2],[2,5,1],[1,5,3],[3,5,0]],dtype='>i4')
    for h,x in [('lh',-5),('rh',5)]:
        for kind,rad in [('white',6),('pial',8)]:
            v=(vertices*rad+np.array([x,0,0])).astype('>f4')
            (p/'surf'/f'{h}.{kind}').write_bytes(b'\xff\xff\xfecreate\n\n'+struct.pack('>2i',len(v),len(faces))+v.tobytes()+faces.tobytes())
        a=np.array([[i,0xff00 if i%2 else 0xff] for i in range(6)],dtype='>i4')
        (p/'label'/f'{h}.aparc.annot').write_bytes(struct.pack('>i',6)+a.tobytes())
    (p/'scripts/recon-all.done').touch()
    m=tmp_path/'products.csv';csv_write(m,[dict(dataset='D',site='S',subject_id='001',visit='V',path=str(p))])
    o=tmp_path/'qc';run_cli('qc','--manifest',m,'--output',o,'--mode','pilot','--workers','1','--local')
    assert read(o/'SUMMARY.csv')[0]['export_status']=='IMAGES_READY'
    assert len(list((o/'images').rglob('*.png')))==3
    with zipfile.ZipFile(o/'PILOT_RETURN.zip') as z:assert z.testzip() is None
