"""Descriptive QC flags, never automatic research exclusions."""
import argparse,math,statistics
from collections import defaultdict
from .common import read_csv,write_csv

def finite(v):
    try:
        x=float(v);return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--qc',required=True);p.add_argument('--output',required=True);p.add_argument('--thickness');p.add_argument('--z-threshold',type=float,default=3);a=p.parse_args()
    if not math.isfinite(a.z_threshold) or a.z_threshold<=0:p.error('Positive finite threshold required')
    rows=read_csv(a.qc,['Dataset','Product_Name','Product_Path','Site','Subject_ID','Visit','DK68_valid_thickness','LH_PreFix_Euler','RH_PreFix_Euler','Log_Max_Defect_Vertices','Log_Large_Defect_Warnings'])
    key=lambda r:(r['Dataset'],r['Product_Name']);bykey={key(r):r for r in rows}
    if len(bykey)!=len(rows):raise ValueError('Duplicate QC product key')
    flags=defaultdict(list);outliers=defaultdict(list)
    for r in rows:
        k=key(r); valid=finite(r.get('DK68_valid_thickness'))
        if valid!=68:flags[k].append('DK68_INCOMPLETE_OR_UNKNOWN')
        if (finite(r.get('Log_Large_Defect_Warnings')) or 0)>0:flags[k].append('HISTORICAL_LARGE_DEFECT')
        if (finite(r.get('Log_Topology_Failure_Warnings')) or 0)>0:flags[k].append('HISTORICAL_TOPOLOGY_FAILURE')
        for field in ('LH_PreFix_Euler','RH_PreFix_Euler','Log_Max_Defect_Vertices'):
            if finite(r.get(field)) is None:flags[k].append('MISSING_'+field)
        for field in ('LH_White_Euler','RH_White_Euler'):
            x=finite(r.get(field))
            if x is None:flags[k].append('MISSING_'+field)
            elif x!=2:flags[k].append('FINAL_EULER_REVIEW_'+field)
        if r.get('Done_Marker')!='YES' or r.get('Log_Last_Terminal')!='SUCCESS':flags[k].append('COMPLETION_REVIEW')
        if r.get('Critical_File_Issues') not in (None,'','NA'):flags[k].append('CRITICAL_FILE_REVIEW')
    if a.thickness:
        t=read_csv(a.thickness,['Dataset','Product_Name']);tkeys=[key(r) for r in t]
        if len(tkeys)!=len(set(tkeys)) or set(tkeys)!=set(bykey):raise ValueError('Thickness and QC product keys must match one-to-one')
        groups=defaultdict(list)
        for r in t:groups[r['Dataset']].append(r)
        cols=[c for c in t[0] if c.startswith('DK68__') and c.endswith('__ThickAvg')]
        if len(cols)!=68:raise ValueError('Expected 68 DK thickness fields')
        for group,rs in groups.items():
            for col in cols:
                pairs=[(key(r),finite(r.get(col))) for r in rs];vals=[x for _,x in pairs if x is not None and x>0]
                if len(vals)<3:continue
                mean=statistics.mean(vals);sd=statistics.stdev(vals)
                if sd==0:continue
                for k,x in pairs:
                    if x is not None and x>0 and abs(x-mean)/sd>a.z_threshold:outliers[k].append(col)
    result=[]
    for r in rows:
        k=key(r);result.append({**{c:r[c] for c in ('Dataset','Product_Name','Site','Subject_ID','Visit','LH_PreFix_Euler','RH_PreFix_Euler','Log_Max_Defect_Vertices')},'flags':';'.join(flags[k]),'raw_thickness_outliers':';'.join(outliers[k]),'raw_sd_threshold':a.z_threshold if a.thickness else '', 'screen_status':'REVIEW' if flags[k] or outliers[k] else 'NO_SELECTED_FLAG','visual_rating':'NOT_REVIEWED','research_decision':'UNDECIDED'})
    write_csv(a.output,result,list(result[0])); print(f'{len(result)} records; raw unadjusted sample SD screen is not normative Z-score')
