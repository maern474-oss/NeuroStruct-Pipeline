"""Inventory candidate T1 files, preserve headers/hashes; not an automatic scan selection."""
import argparse,gzip,struct,math
from pathlib import Path
from .common import write_csv,sha256

def nifti_header(p):
    with (gzip.open(p,'rb') if p.name.endswith('.gz') else p.open('rb')) as f: h=f.read(540)
    if len(h)<348:raise ValueError('short header')
    endian=next((e for e in ('<','>') if struct.unpack_from(e+'i',h)[0] in (348,540)),None)
    if not endian:raise ValueError('unknown NIfTI header')
    n=struct.unpack_from(endian+'i',h)[0]
    if n==348:
        dim=struct.unpack_from(endian+'8h',h,40);pix=struct.unpack_from(endian+'8f',h,76);q,s=struct.unpack_from(endian+'2h',h,252)
        if h[344:348] not in (b'n+1\0',b'ni1\0'):raise ValueError('unknown NIfTI-1 magic')
    else:
        if len(h)<540 or not h[4:8].startswith((b'n+2',b'ni2')):raise ValueError('invalid NIfTI-2 header')
        dim=struct.unpack_from(endian+'8q',h,16);pix=struct.unpack_from(endian+'8d',h,104);q,s=struct.unpack_from(endian+'2i',h,344)
    if dim[0]<3 or dim[0]>7 or any(d<=0 for d in dim[1:4]) or any(not math.isfinite(x) or x<=0 for x in pix[1:4]):raise ValueError('invalid dimensions/spacing')
    return dict(shape='x'.join(map(str,dim[1:dim[0]+1])),voxel_spacing='x'.join(f'{x:.6g}' for x in pix[1:4]),qform_code=q,sform_code=s,ndim=dim[0],header_status='HEADER_READ')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--output',required=True);p.add_argument('--sha256',action='store_true');a=p.parse_args();root=Path(a.root).resolve(strict=True);rows=[]
    dest=Path(a.output).resolve()
    if root==dest or root in dest.parents:raise ValueError('Output must be outside raw root')
    for f in sorted(root.rglob('*')):
        if not f.is_file() or f.is_symlink() or not f.name.lower().endswith(('.nii','.nii.gz')):continue
        low=f.name.lower();candidate=low.endswith(('_t1w.nii','_t1w.nii.gz')) or low in ('mprage.nii','mprage.nii.gz','anat.nii','anat.nii.gz','anat_rpi.nii','anat_rpi.nii.gz','t1.nii','t1.nii.gz')
        if any('hires' in part.lower() or 'flair' in part.lower() or 't2' in part.lower() for part in f.relative_to(root).parts):candidate=False
        row=dict(path=str(f),relative_path=str(f.relative_to(root)),bytes=f.stat().st_size,filename_t1_candidate='YES' if candidate else 'NO',modality_review='UNVERIFIED',sha256=sha256(f) if a.sha256 else '')
        try:row.update(nifti_header(f))
        except Exception as e:row.update(header_status='ERROR:'+str(e))
        rows.append(row)
    write_csv(dest,rows,['path','relative_path','bytes','filename_t1_candidate','modality_review','sha256','shape','voxel_spacing','qform_code','sform_code','ndim','header_status']);print(f'{len(rows)} NIfTI files; header reading does not verify full voxel data or anatomy')
