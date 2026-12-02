#!/usr/bin/env python3
"""Manifest-based FreeSurfer read-only stats export, v0.1.0. Python >=3.9, stdlib only."""
import argparse, csv, gzip, hashlib, json, math, os, re, shutil, struct, subprocess, sys, time, zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from .common import read_products, new_output
from .curvature import parse_curvature

IDENTITIES = {}

VERSION = '0.1.0'
DK = '''bankssts caudalanteriorcingulate caudalmiddlefrontal cuneus entorhinal fusiform inferiorparietal inferiortemporal isthmuscingulate lateraloccipital lateralorbitofrontal lingual medialorbitofrontal middletemporal parahippocampal paracentral parsopercularis parsorbitalis parstriangularis pericalcarine postcentral posteriorcingulate precentral precuneus rostralanteriorcingulate rostralmiddlefrontal superiorfrontal superiorparietal superiortemporal supramarginal frontalpole temporalpole transversetemporal insula'''.split()
METRICS = dict(zip('NumVert SurfArea GrayVol ThickAvg ThickStd MeanCurv GausCurv FoldInd CurvInd'.split(), 'unitless mm^2 mm^3 mm mm mm^-1 mm^-2 unitless unitless'.split()))
DK_COLS = [f'DK68__{h}__{r}__{m}' for h in ('lh','rh') for r in DK for m in METRICS]
DKT_REGIONS = [r for r in DK if r not in ('bankssts','frontalpole','temporalpole')]
DESTRIEUX_REGIONS = ['G_Ins_lg_and_S_cent_ins', 'G_and_S_cingul-Ant', 'G_and_S_cingul-Mid-Ant', 'G_and_S_cingul-Mid-Post', 'G_and_S_frontomargin', 'G_and_S_occipital_inf', 'G_and_S_paracentral', 'G_and_S_subcentral', 'G_and_S_transv_frontopol', 'G_cingul-Post-dorsal', 'G_cingul-Post-ventral', 'G_cuneus', 'G_front_inf-Opercular', 'G_front_inf-Orbital', 'G_front_inf-Triangul', 'G_front_middle', 'G_front_sup', 'G_insular_short', 'G_oc-temp_lat-fusifor', 'G_oc-temp_med-Lingual', 'G_oc-temp_med-Parahip', 'G_occipital_middle', 'G_occipital_sup', 'G_orbital', 'G_pariet_inf-Angular', 'G_pariet_inf-Supramar', 'G_parietal_sup', 'G_postcentral', 'G_precentral', 'G_precuneus', 'G_rectus', 'G_subcallosal', 'G_temp_sup-G_T_transv', 'G_temp_sup-Lateral', 'G_temp_sup-Plan_polar', 'G_temp_sup-Plan_tempo', 'G_temporal_inf', 'G_temporal_middle', 'Lat_Fis-ant-Horizont', 'Lat_Fis-ant-Vertical', 'Lat_Fis-post', 'Pole_occipital', 'Pole_temporal', 'S_calcarine', 'S_central', 'S_cingul-Marginalis', 'S_circular_insula_ant', 'S_circular_insula_inf', 'S_circular_insula_sup', 'S_collat_transv_ant', 'S_collat_transv_post', 'S_front_inf', 'S_front_middle', 'S_front_sup', 'S_interm_prim-Jensen', 'S_intrapariet_and_P_trans', 'S_oc-temp_lat', 'S_oc-temp_med_and_Lingual', 'S_oc_middle_and_Lunatus', 'S_oc_sup_and_transversal', 'S_occipital_ant', 'S_orbital-H_Shaped', 'S_orbital_lateral', 'S_orbital_med-olfact', 'S_parieto_occipital', 'S_pericallosal', 'S_postcentral', 'S_precentral-inf-part', 'S_precentral-sup-part', 'S_suborbital', 'S_subparietal', 'S_temporal_inf', 'S_temporal_sup', 'S_temporal_transverse']
ATLAS_COLS = [f'{a}__{h}__{r}__{m}' for a,rs in [('DKT',DKT_REGIONS),('Destrieux',DESTRIEUX_REGIONS)] for h in ('lh','rh') for r in rs for m in METRICS]
IDENT = 'Dataset Product_Name Product_Path Subject_ID Subject_ID_original Site Site_original Visit Archive_ID Identity_Status'.split()
QC = 'QC_Status Visual_QC Engineering_Status Extraction_Status Numerical_Screen DKT62_valid_thickness Destrieux148_valid_thickness DK68_valid_thickness DK68_missing_regions DK68_duplicate_regions DK68_extra_regions DK68_invalid_thickness DK68_nonpositive_area_or_vertices DK68_small_vertex_regions DK68_min_thickness DK68_max_thickness DK68_min_vertices FreeSurfer_Version Done_Marker Log_Last_Terminal Log_Large_Defect_Warnings Log_Max_Defect_Vertices Log_Segfault_Mentions Log_Topology_Failure_Warnings Recon_Runtime_Hours Input_T1_Count Input_T1_Evidence Input_T1_Paths LH_PreFix_Euler RH_PreFix_Euler LH_PreFix_Euler_Source RH_PreFix_Euler_Source LH_PreFix_Holes RH_PreFix_Holes LH_White_Euler RH_White_Euler LH_White_Euler_Source RH_White_Euler_Source Running_Lock_Count Critical_File_Issues Stats_File_Count Stats_Parse_Issues Duplicate_Visit Issues'.split()
EXPECTED_STATS = ['lh.aparc.stats','rh.aparc.stats','aseg.stats','lh.aparc.a2009s.stats','rh.aparc.a2009s.stats','lh.aparc.DKTatlas.stats','rh.aparc.DKTatlas.stats','wmparc.stats','lh.w-g.pct.stats','rh.w-g.pct.stats']
KEY_FILES = ['scripts/recon-all.log','scripts/recon-all.done'] + ['mri/'+s+'.mgz' for s in ('orig','brainmask','brain','wm','aseg','aparc+aseg')] + ['surf/'+h+'.'+s for h in ('lh','rh') for s in ('white','pial','thickness')] + ['label/'+h+'.aparc.annot' for h in ('lh','rh')]
LONG = 'Dataset Product_Name Stats_File Line_Number Kind Region SegId Row_Index Metric Unit Description Raw_Value Value Value_Status Wide_Column'.split()
FILE_FIELDS = 'Dataset Product_Name Relative_Path Bytes SHA256 Status Data_Rows Parsed_Values Unparsed_Rows Header_Subject Notes'.split()
ISSUE_FIELDS = 'Dataset Product_Name Relative_Path Issue Detail'.split()


def identity(name, phase, path):
    row=IDENTITIES[(phase,str(path))]
    return dict(Dataset=phase, Product_Name=name, Product_Path=str(path), Subject_ID=row['subject_id'], Subject_ID_original=row['subject_id'], Site=row['site'], Site_original=row['site'], Visit=row['visit'], Archive_ID=row.get('archive_id') or 'NA', Identity_Status='PARSED')


def read_text(p):
    return p.read_text(encoding='utf-8',errors='replace')


def number(raw):
    try:
        x=float(raw)
        if not math.isfinite(x): return 'NA','NONFINITE'
        return raw,'NUMERIC'
    except (ValueError,TypeError):
        return 'NA','NONNUMERIC'


def unit_norm(u):
    u=u.strip()
    return {'mm2':'mm^2','mm3':'mm^3','mm²':'mm^2','mm³':'mm^3','none':'unitless','dimensionless':'unitless','-':'unitless'}.get(u,u or 'NA')


def file_family(rel):
    n=Path(rel).name.removesuffix('.gz')
    if n in ('lh.aparc.stats','rh.aparc.stats'): return 'DK68', n[:2]
    if n in ('lh.aparc.a2009s.stats','rh.aparc.a2009s.stats'): return 'Destrieux',n[:2]
    if n.lower() in ('lh.aparc.dktatlas.stats','rh.aparc.dktatlas.stats','lh.aparc.dktatlas40.stats','rh.aparc.dktatlas40.stats'): return 'DKT',n[:2]
    if n in ('lh.curv.stats','rh.curv.stats'): return 'Curvature',n[:2]
    if n=='aseg.stats': return 'ASEG',''
    if n=='wmparc.stats': return 'WhiteMatter',''
    if n in ('lh.w-g.pct.stats','rh.w-g.pct.stats'): return 'GrayWhiteContrast',n[:2]
    return 'Other',rel


def colname(rel, kind, region, metric):
    if kind=='Measure': return f'Global__{rel}__{region}__{metric}'
    fam,side=file_family(rel)
    # For extra/alternative files retain full source in column to prevent collisions.
    if fam=='DK68' and rel not in ('lh.aparc.stats','rh.aparc.stats'): fam,side='Other',rel
    if fam in ('DKT','Destrieux','GrayWhiteContrast') and rel not in EXPECTED_STATS: side=rel
    return '__'.join(x for x in (fam,side,region,metric) if x)


def parse_stats(blob, rel, emit, issue):
    try:
        data=gzip.decompress(blob) if rel.endswith('.gz') else blob
        text=data.decode('utf-8')
    except Exception as e:
        issue(rel,'UNREADABLE_STATS',str(e)); return (0,0,1,'NA','UNPARSED')
    if rel in ('lh.curv.stats','rh.curv.stats','lh.curv.stats.gz','rh.curv.stats.gz'):
        return parse_curvature(text,rel,emit,issue)
    headers=None; tc=defaultdict(dict); rawrows=[]; measures=[]; subject='NA'; declared=None; bad=0; emitted=0; header_conflict=False
    for i,line in enumerate(text.splitlines(),1):
        s=line.strip()
        if not s: continue
        if s.startswith('#'):
            s=s[1:].strip()
            if re.match(r'^ColHeaders\s+',s):
                if headers is not None and headers!=s.split()[1:]: issue(rel,'MULTIPLE_HEADERS',str(i)); bad+=1; header_conflict=True
                headers=s.split()[1:]
            elif re.match(r'^TableCol\s+',s):
                m=re.match(r'TableCol\s+(\d+)\s+(ColHeader|Units|FieldName)\s+(.+)',s)
                if m: tc[int(m[1])][m[2]]=m[3].strip()
            elif re.match(r'^Measure\s+',s): measures.append((i,s.split(None,1)[1]))
            elif re.match(r'^subjectname\s+',s): subject=s.split(None,1)[1]
            elif s.startswith('NRows '):
                try: declared=int(s.split()[1])
                except ValueError: pass
            continue
        rawrows.append((i,s))
    if headers is None and tc and all('ColHeader' in c for c in tc.values()) and sorted(tc)==list(range(1,len(tc)+1)):
        headers=[tc[j]['ColHeader'] for j in sorted(tc)]
    meta={c.get('ColHeader'):c for c in tc.values() if 'ColHeader' in c}
    for i,s in measures:
        try:
            a=[x.strip() for x in next(csv.reader([s],skipinitialspace=True))]
            if len(a)<5: raise ValueError('expected Measure name, field, description, value, unit')
            region,metric=a[:2]; desc=', '.join(a[2:-2]); raw,unit=a[-2:]
            emit(rel,i,'Measure',region,'','',metric,unit_norm(unit),desc,raw); emitted+=1
        except Exception as e: issue(rel,'UNPARSED_MEASURE',f'line {i}: {e}; {s}'); bad+=1
    if declared is not None and declared!=len(rawrows): issue(rel,'ROW_COUNT_MISMATCH',f'declared {declared}; observed {len(rawrows)}'); bad+=1
    if rawrows and (header_conflict or not headers or len(headers)!=len(set(headers))):
        issue(rel,'UNRECOGNIZED_TABLE','No unique explicit headers; raw source preserved'); bad+=len(rawrows)
    else:
        for i,s in rawrows:
            a=s.split()
            if len(a)!=len(headers): issue(rel,'ROW_WIDTH_MISMATCH',f'line {i}: expected {len(headers)}, got {len(a)}; {s}'); bad+=1; continue
            row=dict(zip(headers,a)); label=next((k for k in ('StructName','StructureName','LabelName','RegionName','Region','Label','Name') if k in row),None)
            if label is None and 'SegId' not in row and 'Index' not in row:
                issue(rel,'NO_REGION_IDENTIFIER',f'line {i}: {s}'); bad+=1; continue
            region=row[label] if label else 'SegId_'+row['SegId'] if 'SegId' in row else 'Index_'+row['Index']
            for metric,raw in row.items():
                if metric in (label,'SegId','Index'): continue
                md=meta.get(metric,{})
                unit=unit_norm(md.get('Units',METRICS.get(metric,'NA') if file_family(rel)[0] in ('DK68','DKT','Destrieux') else 'NA'))
                emit(rel,i,'Table',region,row.get('SegId',''),row.get('Index',''),metric,unit,md.get('FieldName',''),raw); emitted+=1
    status='PARTIAL' if bad and emitted else 'UNPARSED' if bad or not emitted else 'PARSED'
    if not emitted and not bad: issue(rel,'NO_MEASUREMENTS','No supported table or Measure fields')
    return len(rawrows),emitted,bad,subject,status


def binary_check(p, rel):
    try:
        if not p.is_file(): return 'MISSING'
        if rel.endswith('recon-all.done'): return 'PRESENT'
        if not p.stat().st_size: return 'EMPTY'
        if rel.endswith('.mgz'):
            with gzip.open(p,'rb') as f: h=f.read(284)
            if len(h)!=284: return 'BAD_MGH_HEADER'
            v,x,y,z,n,t,_=struct.unpack('>7i',h[:28])
            return 'HEADER_OK' if v==1 and min(x,y,z,n)>0 and t in (0,1,3,4) else 'BAD_MGH_HEADER'
        if rel.endswith(('.white','.pial')):
            with p.open('rb') as f:
                if f.read(3)!=b'\xff\xff\xfe': return 'UNSUPPORTED_SURFACE_MAGIC'
                f.readline(4096); f.readline(4096); nv,nf=struct.unpack('>2i',f.read(8)); size=f.tell()+12*(nv+nf)
            return 'HEADER_LENGTH_OK' if min(nv,nf)>0 and p.stat().st_size>=size else 'BAD_SURFACE_LENGTH'
        return 'PRESENT'
    except Exception as e: return 'ERROR:'+str(e)


def euler_run(exe,p):
    if not exe or not p.is_file(): return None,''
    try:
        r=subprocess.run([exe,str(p)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=90,check=False)
        # Known FreeSurfer output: euler # = v-e+f = 2g-2: ... = -42 --> 22 holes
        m=re.search(r'=\s*(-?\d+)\s*-->\s*\d+\s+holes',r.stdout,re.I)
        if not m: m=re.search(r'\bEuler\s+(?:number|#)\s*[:=]\s*(-?\d+)\s*$',r.stdout,re.I|re.M)
        if r.returncode==0 and m: return int(m[1]),'mris_euler_number:'+p.name
        return None,'UNPARSED_OR_EXIT_'+str(r.returncode)+':'+r.stdout[-200:].replace('\n',' ')
    except Exception as e: return None,str(e)


def inspect_subject(args):
    phase,p,euler_exe=args; ident=identity(p.name,phase,p)
    q=dict.fromkeys(QC,'NA'); q.update(Visual_QC='NOT_PERFORMED',Duplicate_Visit='NO')
    vals={}; defs={}; rows=[]; issues=[]; inventory=[]; raws=[]; seen=Counter(); dkrows=defaultdict(set); invalid=[]; tiny=[]; low=[]; critical=[]
    def issue(rel,code,detail): issues.append([phase,p.name,rel,code,str(detail)])
    def emit(rel,i,kind,region,segid,index,metric,unit,desc,raw):
        value,status=number(raw); col=colname(rel,kind,region,metric)
        seen[col]+=1
        if seen[col]>1:
            vals[col]='NA'; issue(rel,'DUPLICATE_METRIC',col)
        else: vals[col]=value
        # Do not silently conflate multiple sources or units.
        defs.setdefault(col,set()).add((rel,kind,region,metric,unit,desc))
        rows.append([phase,p.name,rel,i,kind,region,segid,index,metric,unit,desc,raw,value,status,col])
        if status!='NUMERIC' and not (file_family(rel)[0]=='GrayWhiteContrast' and region=='unknown' and metric=='SNR' and status=='NONFINITE'):
            issue(rel,status,f'{region}:{metric}={raw}')
        # unknown is not an anatomical ROI; keep raw token but mark expected non-applicability.
        if file_family(rel)[0]=='GrayWhiteContrast' and region=='unknown' and metric=='SNR' and status=='NONFINITE': rows[-1][13]='NOT_APPLICABLE'
        if rel in ('lh.aparc.stats','rh.aparc.stats') and kind=='Table':
            h=rel[:2]; dkrows[h].add(region)
            if region in DK and status=='NUMERIC':
                x=float(value)
                if metric=='ThickAvg' and x<=0: invalid.append(h+':'+region)
                if metric in ('NumVert','SurfArea') and x<=0: low.append(h+':'+region+':'+metric)
                if metric=='NumVert' and x<50: tiny.append(h+':'+region)
    if ident['Identity_Status']!='PARSED': issue('','IDENTITY_REVIEW',ident['Identity_Status'])
    stats=p/'stats'; before={}
    if stats.is_dir():
        try:
            # No directory symlink traversal; raw stats files preserved byte-for-byte.
            for root,dirs,files in os.walk(stats,followlinks=False,onerror=lambda e: issue('stats','STATS_DIR_READ_ERROR',str(e))):
                for d in list(dirs):
                    if (Path(root)/d).is_symlink(): issue(str((Path(root)/d).relative_to(stats)),'STATS_DIR_SYMLINK_SKIPPED','not traversed'); dirs.remove(d)
                for name in sorted(files):
                    f=Path(root)/name; rel=f.relative_to(stats).as_posix()
                    if not f.is_file():
                        issue(rel,'NONREGULAR_STATS_ENTRY','not read'); continue
                    if f.is_symlink(): issue(rel,'STATS_FILE_SYMLINK','read only; target='+str(f.resolve()))
                    try:
                        s=f.stat(); before[rel]=(s.st_size,s.st_mtime_ns); blob=f.read_bytes(); digest=hashlib.sha256(blob).hexdigest()
                        raws.append((rel,blob))
                        n,v,b,subject,status=parse_stats(blob,rel,emit,issue)
                        inventory.append([phase,p.name,rel,len(blob),digest,status,n,v,b,subject,''])
                        if subject!='NA' and subject!=p.name: issue(rel,'HEADER_SUBJECT_MISMATCH',subject)
                        if status!='PARSED': issue(rel,'STATS_'+status,'raw source archived')
                    except Exception as e:
                        issue(rel,'STATS_READ_ERROR',str(e)); inventory.append([phase,p.name,rel,'NA','NA','READ_ERROR',0,0,0,'NA',str(e)])
        except Exception as e: issue('stats','STATS_DIR_READ_ERROR',str(e))
    else: issue('stats','STATS_DIR_MISSING','')
    actual={r[2] for r in inventory}
    for rel in EXPECTED_STATS:
        if rel not in actual:
            issue(rel,'MISSING_CORE_STATS' if rel in EXPECTED_STATS[:3] else 'MISSING_OPTIONAL_STATS','not generated or unavailable')
    for rel, old in before.items():
        try:
            s=(stats/rel).stat()
            if (s.st_size,s.st_mtime_ns)!=old: issue(rel,'CHANGED_DURING_READ','')
        except OSError: issue(rel,'CHANGED_DURING_READ','not accessible after read')
    q['Stats_File_Count']=len(inventory)
    missing=[]; extra=[]; duplicate=[]; th=[]; vertices=[]
    for h in ('lh','rh'):
        missing.extend(h+':'+r for r in DK if r not in dkrows[h]); extra.extend(h+':'+r for r in sorted(dkrows[h]-set(DK)))
        for r in DK:
            for m in METRICS:
                c=f'DK68__{h}__{r}__{m}'; v=vals.get(c,'NA')
                if seen[c]>1 and m=='ThickAvg': duplicate.append(h+':'+r)
                if m=='ThickAvg':
                    if v=='NA' or float(v)<=0: invalid.append(h+':'+r)
                    else: th.append(float(v))
                if m=='NumVert' and v!='NA': vertices.append(float(v))
    q.update(DK68_valid_thickness=len(th), DK68_missing_regions=';'.join(missing), DK68_duplicate_regions=';'.join(duplicate),DK68_extra_regions=';'.join(extra),DK68_invalid_thickness=';'.join(sorted(set(invalid))), DK68_nonpositive_area_or_vertices=';'.join(low),DK68_small_vertex_regions=';'.join(tiny),DK68_min_thickness=min(th,default='NA'),DK68_max_thickness=max(th,default='NA'),DK68_min_vertices=min(vertices,default='NA'))
    # Core metrics are a fixed schema; missing non-thickness values also flagged.
    if missing or invalid or duplicate: issue('stats','DK68_THICKNESS_INCOMPLETE',f'{len(th)}/68 valid')
    missing_metrics=[c for c in DK_COLS if vals.get(c,'NA')=='NA']
    if missing_metrics: issue('stats','DK68_METRICS_INCOMPLETE',str(len(missing_metrics))+' of 612')
    if extra: issue('stats','DK_EXTRA_REGIONS',';'.join(extra))
    if low: issue('stats','NONPOSITIVE_AREA_VERTICES',';'.join(low))
    if tiny: issue('stats','SMALL_VERTEX_SCREEN_LT50',';'.join(tiny))
    for rel in KEY_FILES:
        result=binary_check(p/rel,rel)
        if result not in ('PRESENT','HEADER_OK','HEADER_LENGTH_OK'): critical.append(rel+':'+result); issue(rel,'CRITICAL_FILE_REVIEW',result)
    q['Critical_File_Issues']=';'.join(critical)
    script=p/'scripts'; lp=script/'recon-all.log'; text=''
    try: text=read_text(lp)
    except Exception as e: issue('scripts/recon-all.log','LOG_READ_ERROR',str(e))
    q['Done_Marker']='YES' if (script/'recon-all.done').is_file() else 'NO'
    endings=list(re.finditer(r'finished without error|exited with errors|exited with error|recon-all[^\n]*\b(?:ERROR|FAILED)\b',text,re.I))
    q['Log_Last_Terminal']='SUCCESS' if endings and 'finished without error' in endings[-1][0].lower() else 'ERROR' if endings else 'UNKNOWN'
    vtext=''
    for f in (script/'build-stamp.txt', script/'recon-all.cmd'):
        if f.is_file():
            try: vtext+=read_text(f)+'\n'
            except OSError: pass
    versions=set(re.findall(r'freesurfer[^\n/ ]*?-(\d+\.\d+\.\d+)(?:-|\b)',vtext+'\n'+text,re.I))
    q['FreeSurfer_Version']=';'.join(sorted(versions)) if versions else 'NA'
    if q['FreeSurfer_Version']!='7.4.1': issue('scripts','VERSION_REVIEW',q['FreeSurfer_Version'])
    if q['Done_Marker']!='YES' or q['Log_Last_Terminal']!='SUCCESS': issue('scripts','COMPLETION_REVIEW',q['Log_Last_Terminal'])
    q['Running_Lock_Count']=len(list(script.glob('IsRunning*'))) if script.is_dir() else 0
    if q['Running_Lock_Count']: issue('scripts','RUNNING_MARKER_PRESENT','May be stale; not proof of active process')
    if text:
        q['Log_Large_Defect_Warnings']=len(re.findall(r'A large defect has been detected',text,re.I))
        nums=[int(x) for x in re.findall(r'CORRECTING DEFECT[^\n]*?vertices\s*=\s*(\d+)',text,re.I)]
        q['Log_Max_Defect_Vertices']=max(nums,default='NA')
        q['Log_Segfault_Mentions']=len(re.findall(r'Segmentation fault|signal 11|SIGSEGV',text,re.I))
        q['Log_Topology_Failure_Warnings']=len(re.findall(r'topology correction failed|topology fix failed|mris_fix_topology[^\n]*failed',text,re.I))
        # Only explicit elapsed time reported by recon-all; not sums of child runtimes.
        t=re.findall(r'recon-all[^\n]*?run time\s*[:=]?\s*(\d+)\s*(?:hours?|hrs?)\s*(\d+)\s*(?:minutes?|mins?)\s*(\d+)\s*(?:seconds?|secs?)',text,re.I)
        if (rt:=re.findall(r'recon-all-run-time-hours\s+([0-9.]+)',text,re.I)): q['Recon_Runtime_Hours']=rt[-1]
        elif t: q['Recon_Runtime_Hours']=round(int(t[-1][0])+int(t[-1][1])/60+int(t[-1][2])/3600,6)
        elif (t:=re.findall(r'recon-all[^\n]*?run time\s*[:=]?\s*([0-9.]+)\s*hours?',text,re.I)): q['Recon_Runtime_Hours']=t[-1]
    # Explicit import command evidence; no inference from orig file count alone.
    try: cmdtext=read_text(script/'recon-all.cmd')
    except OSError: cmdtext=''
    cmds=[ln for ln in (cmdtext+'\n'+text).splitlines() if re.search(r'\brecon-all\b',ln) and re.search(r'(?:^|\s)-i\s+',ln)]
    if cmds:
        import shlex
        try:
            a=shlex.split(cmds[-1]); inputs=[a[i+1] for i,t in enumerate(a[:-1]) if t=='-i']
            q.update(Input_T1_Count=len(inputs),Input_T1_Paths=json.dumps(inputs,ensure_ascii=False),Input_T1_Evidence='LAST_EXPLICIT_IMPORT_COMMAND')
        except ValueError: issue('scripts','INPUT_COMMAND_PARSE_ERROR',cmds[-1])
    if q['Input_T1_Count']=='NA':
        # Actual mri_convert imports into orig/NNN.mgz, excluding intermediate conversions.
        imports={}
        for ln in text.splitlines():
            m=re.search(r'(?:^|\s)(?:\S*/)?mri_convert\s+(\S+)\s+(\S*/mri/orig/(\d{3})\.mgz)(?:\s|$)',ln)
            if m and m[1].lower().endswith(('.nii','.nii.gz','.mgz','.mgh')): imports[m[3]]=m[1]
        if imports: q.update(Input_T1_Count=len(imports),Input_T1_Paths=json.dumps([imports[k] for k in sorted(imports)],ensure_ascii=False),Input_T1_Evidence='LOG_MRI_CONVERT_ORIG_IMPORTS')
    # Euler from explicit pre-fix log or aseg surface holes; optional read-only surface tool.
    e=re.findall(r'orig\.nofix\s+lheno\s*=\s*(-?\d+)\s*,?\s*rheno\s*=\s*(-?\d+)',text,re.I)
    for i,h in enumerate(('lh','rh')):
        H=h.upper(); hole=vals.get(f'Global__aseg.stats__{h}SurfaceHoles__{h}SurfaceHoles','NA'); q[H+'_PreFix_Holes']=hole; hole_source='aseg.stats'
        if hole=='NA':
            hh=re.findall(r'orig\.nofix\s+lhholes\s*=\s*(\d+)\s*,?\s*rhholes\s*=\s*(\d+)',text,re.I)
            if hh: hole=hh[-1][i]; q[H+'_PreFix_Holes']=hole; hole_source='recon-all.log:orig.nofix holes'
        if e: q[H+'_PreFix_Euler']=e[-1][i]; q[H+'_PreFix_Euler_Source']='recon-all.log:orig.nofix'
        elif hole!='NA' and float(hole)>=0 and float(hole).is_integer():
            q[H+'_PreFix_Euler']=2-2*int(float(hole)); q[H+'_PreFix_Euler_Source']='derived_2_minus_2holes:'+hole_source
        elif euler_exe:
            num,src=euler_run(euler_exe,p/'surf'/f'{h}.orig.nofix')
            if num is not None: q[H+'_PreFix_Euler']=num; q[H+'_PreFix_Euler_Source']=src
            elif src: issue(f'surf/{h}.orig.nofix','EULER_UNAVAILABLE',src)
        if euler_exe:
            num,src=euler_run(euler_exe,p/'surf'/f'{h}.white')
            if num is not None:
                q[H+'_White_Euler']=num; q[H+'_White_Euler_Source']=src
                if num!=2: issue(f'surf/{h}.white','WHITE_EULER_NOT_2',num)
            elif src: issue(f'surf/{h}.white','EULER_UNAVAILABLE',src)
    if q['Log_Large_Defect_Warnings'] not in ('NA',0): issue('scripts/recon-all.log','LARGE_DEFECT_WARNING','Historical log mentions; inspect visually')
    if q['Log_Segfault_Mentions'] not in ('NA',0): issue('scripts/recon-all.log','SEGFAULT_MENTION','Historical log mentions; inspect terminal status')
    if q['Log_Topology_Failure_Warnings'] not in ('NA',0): issue('scripts/recon-all.log','TOPOLOGY_WARNING','Historical log mentions')
    q['Stats_Parse_Issues']=sum(r[5]!='PARSED' for r in inventory)
    for atlas,regions,field in [('DKT',DKT_REGIONS,'DKT62_valid_thickness'),('Destrieux',DESTRIEUX_REGIONS,'Destrieux148_valid_thickness')]:
        valid=sum(vals.get(f'{atlas}__{h}__{r}__ThickAvg','NA')!='NA' and float(vals[f'{atlas}__{h}__{r}__ThickAvg'])>0 for h in ('lh','rh') for r in regions)
        q[field]=valid
        if valid!=2*len(regions):issue('stats',atlas+'_THICKNESS_INCOMPLETE',f'{valid}/{2*len(regions)} valid')
    q['Engineering_Status']='REVIEW' if critical or q['Done_Marker']!='YES' or q['Log_Last_Terminal']!='SUCCESS' or q['Running_Lock_Count'] or q['FreeSurfer_Version']!='7.4.1' or len(th)!=68 else 'SCREEN_PASS'
    extraction_codes={'UNREADABLE_STATS','UNRECOGNIZED_TABLE','ROW_WIDTH_MISMATCH','NO_REGION_IDENTIFIER','MULTIPLE_HEADERS','STATS_READ_ERROR','STATS_DIR_READ_ERROR','CHANGED_DURING_READ','DUPLICATE_METRIC','HEADER_SUBJECT_MISMATCH','MISSING_CORE_STATS','MISSING_OPTIONAL_STATS'}
    q['Extraction_Status']='REVIEW' if q['Stats_Parse_Issues'] or any(r[3] in extraction_codes for r in issues) else 'SCREEN_PASS'
    q['Numerical_Screen']='REVIEW' if missing or invalid or duplicate or low or tiny or q['Log_Large_Defect_Warnings'] not in ('NA',0) or q['Log_Topology_Failure_Warnings'] not in ('NA',0) or q['Destrieux148_valid_thickness']!=148 or q['DKT62_valid_thickness']!=62 else 'NO_SELECTED_FLAG'

    codes=sorted({r[3] for r in issues if r[3]!='MISSING_OPTIONAL_STATS'})
    q['Issues']=';'.join(codes)
    q['QC_Status']='REVIEW' if codes else 'SCREEN_PASS'
    return ident,q,vals,defs,rows,issues,inventory,raws


def writer(path,fields):
    f=path.open('w',encoding='utf-8-sig',newline=''); w=csv.writer(f); w.writerow(fields); return f,w


def write_dicts(path,fields,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows)


def validate_csv(path,expected,columns):
    with path.open(encoding='utf-8-sig',newline='') as f:
        r=csv.reader(f); header=next(r); assert header==columns and len(header)==len(set(header)),path
        count=0
        for a in r:
            if len(a)!=len(header): raise ValueError(f'{path}: wrong column count at row {count+2}')
            count+=1
        assert count==expected,(path,count,expected)
    return count


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--manifest',required=True); ap.add_argument('--output',required=True)
    ap.add_argument('--workers',type=int,default=4); ap.add_argument('--euler-exe',default=''); ap.add_argument('--no-zip',action='store_true')
    a=ap.parse_args()
    if not 1<=a.workers<=8: ap.error('workers must be 1..8')
    products=read_products(a.manifest); data=defaultdict(list); roots=defaultdict(list)
    all_ids=[]; excluded=[]; defs=defaultdict(set); counts={}; seen_ids=defaultdict(list); cross_ids=defaultdict(set)
    for row in products:
        phase=row['dataset']; path=Path(row['path']); IDENTITIES[(phase,str(path))]=row
        data[phase].append(path); roots[phase].append(str(path)); d=identity(path.name,phase,path); all_ids.append(d)
        seen_ids[(phase,d['Site'],d['Subject_ID'],d['Visit'])].append(path.name); cross_ids[d['Subject_ID']].add(phase)
    counts={k:len(v) for k,v in data.items()}; expected=counts.copy()
    out=new_output(a.output,[Path(row['path']) for row in products]); start=time.time()
    shutil.copyfile(__file__,out/'extract_stats.py'); (out/'RUN_STATUS.txt').write_text('RUNNING\n')
    shutil.copyfile(a.manifest,out/'PRODUCTS.csv')
    euler_exe=str(Path(a.euler_exe).resolve()) if a.euler_exe and os.access(a.euler_exe,os.X_OK) else ''
    if a.euler_exe and not euler_exe: print('WARN: Euler executable unavailable; use stats/log evidence only',flush=True)
    write_dicts(out/'Subject_Inventory.csv',IDENT,all_ids)
    with (out/'Excluded_Entries.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(['Dataset','Entry','Path','Reason']);w.writerows(excluded)
    duplicates={k:v for k,v in seen_ids.items() if len(v)>1}
    with (out/'Duplicate_Subjects.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(['Dataset','Site','Subject_ID','Visit','Product_Names']);w.writerows([(*k,';'.join(v)) for k,v in sorted(duplicates.items())])
    with (out/'Cross_Cohort_UID_Review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Subject_ID','Datasets','Note']);w.writerows((u,';'.join(sorted(s)),'same numeric ID; verify identity, not proof of same person') for u,s in sorted(cross_ids.items()) if len(s)>1)
    files_f,files_w=writer(out/'Stats_File_Inventory.csv',FILE_FIELDS); issue_f,issue_w=writer(out/'Issues.csv',ISSUE_FIELDS); miss_f,miss_w=writer(out/'Missing_Files.csv',ISSUE_FIELDS)
    summaries={}; all_columns=set(); issues_count=Counter(); qc_counts=defaultdict(Counter); long_counts={}; file_count=0
    with files_f,issue_f,miss_f,zipfile.ZipFile(out/'Raw_Stats.zip','x',zipfile.ZIP_DEFLATED,compresslevel=4) as rawzip,ThreadPoolExecutor(max_workers=max(1,min(a.workers,8))) as pool:
        for phase,ps in data.items():
            folder=out/phase;folder.mkdir(); lf,lw=writer(folder/'All_Stats_Long.csv',LONG); qf,qw=writer(folder/'QC_Report.csv',IDENT+QC); spool=folder/'_wide.jsonl'; count=0; long_count=0
            with lf,qf,spool.open('w',encoding='utf-8') as sf:
                # Bounded batches avoid accumulating millions of long-form rows in RAM.
                for start_idx in range(0,len(ps),max(4,min(a.workers,8)*2)):
                    batch=ps[start_idx:start_idx+max(4,min(a.workers,8)*2)]
                    for ident,q,vals,definitions,rows,issues,inv,raws in pool.map(inspect_subject,[(phase,p,euler_exe) for p in batch]):
                        k=(phase,ident['Site'],ident['Subject_ID'],ident['Visit'])
                        if k in duplicates:
                            q['Duplicate_Visit']='YES';q['QC_Status']='REVIEW';q['Issues']+=';DUPLICATE_VISIT';issues.append([phase,ident['Product_Name'],'','DUPLICATE_VISIT',';'.join(duplicates[k])])
                        for col,d in definitions.items(): defs[col].update(d)
                        all_columns.update(vals)
                        lw.writerows(rows);long_count+=len(rows);files_w.writerows(inv);file_count+=len(inv)
                        issue_w.writerows(issues);miss_w.writerows(r for r in issues if r[3].startswith('MISSING') or (r[3]=='CRITICAL_FILE_REVIEW' and r[4]=='MISSING'))
                        issues_count.update(r[3] for r in issues);qc_counts[phase][q['QC_Status']]+=1
                        for rel,blob in raws: rawzip.writestr(phase+'/'+ident['Product_Name']+'/'+rel,blob)
                        qw.writerow([ident.get(c,q.get(c,'NA')) for c in IDENT+QC]); sf.write(json.dumps([ident,q,vals],ensure_ascii=False,allow_nan=False)+'\n'); count+=1
                        if count%50==0 or count==len(ps): print(f'{phase}: {count}/{len(ps)} | long rows {long_count}',flush=True)
            long_counts[phase]=long_count
    # Enforce fixed DK schema, shared schema across both cohorts, detect conflicting units.
    all_columns.update(DK_COLS+ATLAS_COLS); conflict=set()
    for c,ds in defs.items():
        units={d[4] for d in ds if d[4]!='NA'}
        if len(units)>1 or (c in DK_COLS and units and units!={METRICS[c.rsplit('__',1)[1]]}): conflict.add(c)
    dictionary=[]
    for c in DK_COLS+ATLAS_COLS+sorted(all_columns-set(DK_COLS+ATLAS_COLS)):
        ds=defs.get(c,set())
        if not ds and c in DK_COLS:
            _,h,r,m=c.split('__');ds={(h+'.aparc.stats','Table',r,m,METRICS[m],'Expected DK field')}
        if not ds and c in ATLAS_COLS:
            atlas,h,r,m=c.split('__');name='aparc.DKTatlas.stats' if atlas=='DKT' else 'aparc.a2009s.stats';ds={(h+'.'+name,'Table',r,m,METRICS[m],'Expected atlas field')}
        for rel,kind,region,metric,unit,desc in sorted(ds):
            dictionary.append(dict(Column=c,Stats_File=rel,Kind=kind,Region=region,Metric=metric,Unit=unit,Description=desc,Unit_Conflict='YES' if c in conflict else 'NO',Wide_Value_Rule='NA on conflict; original in long table' if c in conflict else 'NA if missing/nonfinite/duplicate; preserve finite raw token'))
    write_dicts(out/'Data_Dictionary.csv',['Column','Stats_File','Kind','Region','Metric','Unit','Description','Unit_Conflict','Wide_Value_Rule'],dictionary)
    (out/'Unit_Conflicts.txt').write_text('\n'.join(sorted(conflict))+'\n',encoding='utf-8')
    all_sorted=DK_COLS+sorted(all_columns-set(DK_COLS)); selectors={
        'DK68_Thickness.csv':[c for c in DK_COLS if c.endswith('__ThickAvg')],
        'DK68_Area.csv':[c for c in DK_COLS if c.endswith('__SurfArea')],
        'DK68_Volume.csv':[c for c in DK_COLS if c.endswith('__GrayVol')],
        'DK68_All_Metrics.csv':DK_COLS,
        'Global_Measures.csv':[c for c in all_sorted if c.startswith('Global__')],
        'ASEG_All_Metrics.csv':[c for c in all_sorted if c.startswith('ASEG__')],
        'Destrieux_All_Metrics.csv':[c for c in all_sorted if c.startswith('Destrieux__')],
        'DKT_All_Metrics.csv':[c for c in ATLAS_COLS if c.startswith('DKT__')],
        'DKT_Extra_Metrics.csv':[c for c in all_sorted if c.startswith('DKT__') and c not in ATLAS_COLS],
        'Curvature_All_Metrics.csv':[c for c in all_sorted if c.startswith('Curvature__')],
        'Gray_White_Contrast_ROI.csv':[c for c in all_sorted if c.startswith('GrayWhiteContrast__') and '__unknown__' not in c],
        'White_Matter.csv':[c for c in all_sorted if c.startswith('WhiteMatter__')],
        'Gray_White_Contrast.csv':[c for c in all_sorted if c.startswith('GrayWhiteContrast__')],
        'Master_All.csv':all_sorted}
    validation=[]; coverage={}; affected_units=[]
    qc_counts=defaultdict(Counter)
    for phase,n in counts.items():
        folder=out/phase; spool=folder/'_wide.jsonl'; handles={}; cts=Counter()
        try:
            for name,cols in selectors.items():
                fields=IDENT+(['QC_Status'] if name!='Master_All.csv' else QC)+cols
                f,w=writer(folder/name,fields);handles[name]=(f,w,fields,cols)
            qf,qw=writer(folder/'QC_Report.csv',IDENT+QC)
            with qf,spool.open(encoding='utf-8') as sf:
                for line in sf:
                    ident,q,vals=json.loads(line)
                    affected=sorted(conflict.intersection(vals))
                    if affected:
                        q['QC_Status']='REVIEW'; q['Extraction_Status']='REVIEW'; q['Issues']=';'.join(filter(None,[q['Issues'],'UNIT_CONFLICT']))
                        affected_units.append([phase,ident['Product_Name'],';'.join(affected)])
                        # Valid thickness count must match the exported table after unit masking.
                        q['DK68_valid_thickness']=sum(vals.get(c,'NA')!='NA' and c not in conflict and float(vals[c])>0 for c in DK_COLS if c.endswith('__ThickAvg'))
                    qw.writerow([ident.get(c,q.get(c,'NA')) for c in IDENT+QC]);qc_counts[phase][q['QC_Status']]+=1
                    for c in vals:
                        if c not in conflict and vals[c]!='NA': cts[c]+=1
                    for name,(f,w,fields,cols) in handles.items():
                        meta=IDENT+(['QC_Status'] if name!='Master_All.csv' else QC)
                        w.writerow([ident.get(c,q.get(c,'NA')) for c in meta]+[vals.get(c,'NA') if c not in conflict else 'NA' for c in cols])
        finally:
            for f,*_ in handles.values(): f.close()
        for name,(_,_,fields,cols) in handles.items():
            validate_csv(folder/name,n,fields);validation.append([phase,name,n,len(fields),len(cols),'PASS'])
        validate_csv(folder/'QC_Report.csv',n,IDENT+QC); validation.append([phase,'QC_Report.csv',n,len(IDENT+QC),0,'PASS'])
        validate_csv(folder/'All_Stats_Long.csv',long_counts[phase],LONG); validation.append([phase,'All_Stats_Long.csv',long_counts[phase],len(LONG),0,'PASS'])
        coverage[phase]=cts;spool.unlink();print(phase,'CSV validation PASS',flush=True)
    with (out/'Unit_Conflict_Affected.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Dataset','Product_Name','Columns']);w.writerows(affected_units)
    with (out/'Metric_Coverage.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Column','Dataset','Valid','Total','Unit_Conflict']);w.writerows((c,g,coverage[g][c],counts[g],'YES' if c in conflict else 'NO') for c in all_sorted for g in counts)
    with (out/'Validation.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Dataset','File','Rows','Columns','Metric_Columns','Status']);w.writerows(validation)
    with zipfile.ZipFile(out/'Raw_Stats.zip') as z:
        if z.testzip() is not None: raise RuntimeError('Raw stats archive CRC failed')
    report={'version':VERSION,'actual':counts,'expected':expected,'count_matches':counts==expected,'products':dict(roots),'visual_qc':'NOT_PERFORMED','qc':{k:dict(v) for k,v in qc_counts.items()},'issues':dict(issues_count),'stats_files':file_count,'long_rows':long_counts,'wide_metric_columns':len(all_sorted),'unit_conflict_columns':len(conflict),'duplicate_visit_keys':len(duplicates),'euler_exe':euler_exe or None,'elapsed_seconds':round(time.time()-start,2),'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (out/'RUN_METADATA.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    summary=['# FreeSurfer structural metrics export','',f'Version {VERSION}; explicit product manifest.','Engineering export, not visual or research QC.','', '| Dataset | Products | SCREEN_PASS | REVIEW |','|---|---:|---:|---:|']
    summary += [f'| {g} | {n} | {qc_counts[g]["SCREEN_PASS"]} | {qc_counts[g]["REVIEW"]} |' for g,n in counts.items()]
    summary += ['',f'Stats files: {file_count}; long rows: {sum(long_counts.values())}; metric columns: {len(all_sorted)}.','Raw values and unparsed files retained; see Issues.csv, Data_Dictionary.csv and Raw_Stats.zip.']
    (out/'SUMMARY.md').write_text('\n'.join(summary)+'\n',encoding='utf-8');(out/'RUN_STATUS.txt').write_text('COMPLETE_WITH_REVIEW\n' if counts!=expected or conflict or any(v['REVIEW'] for v in qc_counts.values()) else 'COMPLETE\n')
    if not a.no_zip:
        archive=out.with_suffix('.zip')
        with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for p in sorted(out.rglob('*')):
                if p.is_file(): z.write(p,p.relative_to(out.parent).as_posix())
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:
                (out/'RUN_STATUS.txt').write_text('CSV_COMPLETE_ARCHIVE_FAILED\n'); raise RuntimeError('Output archive CRC failed')
        print('DOWNLOAD ZIP:',archive,flush=True)
    print(json.dumps(report,ensure_ascii=False,indent=2));print('OUTPUT:',out,flush=True)

if __name__=='__main__': main()
