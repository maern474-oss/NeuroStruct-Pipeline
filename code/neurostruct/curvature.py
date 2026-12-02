"""Explicit parser for the FreeSurfer 7.4.1 curv.stats block format.
Units are preserved when stated; unlabeled integral units remain NA.
Unknown lines are reported instead of guessing.
"""
import re

NUM=r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|[-+]?(?:nan|inf(?:inity)?)'
PAIR=rf'({NUM})\s*\+\-\s*({NUM})(?:\s+(mm(?:\^-?[12]|\^2)?))?'
HEADER=rf"(Raw|K|H|k1|k2|S|C|BE|FI) <mean> \+\- <std> \(using '([lr]h\.(?:curv|sulc|smoothwm))'\):\s*{PAIR}"
SIGNS=('Natural','Rectified','Positive','Negative')

def parse_curvature(text,rel,emit,issue):
    count=0;bad=0;rows=0;block=None;prefix=None;unit='NA';seen=set();seen_fields=set()
    def error(i,line):
        nonlocal bad
        bad+=1;issue(rel,'CURV_UNRECOGNIZED_LINE',f'{i}: {line}')
    def put(i,region,field,raw,u='NA',desc=''):
        nonlocal count,bad
        key=(region,field)
        if key in seen_fields:bad+=1;issue(rel,'CURV_DUPLICATE_FIELD',f'{i}: {region}:{field}')
        seen_fields.add(key);emit(rel,i,'Curvature',region,'','',field,u,desc,raw);count+=1
    for i,line in enumerate(text.splitlines(),1):
        line=line.strip()
        if not line:continue
        rows+=1
        m=re.fullmatch(HEADER,line,re.I)
        if m:
            prefix,source,mean,std,u=m.groups();block=prefix if prefix!='Raw' else 'Raw_'+source.split('.')[-1];unit=u or 'NA'
            if block in seen or source[:2]!=rel[:2]:error(i,line)
            seen.add(block);put(i,block,'Mean',mean,unit,'Block mean as printed; '+source);put(i,block,'StdDev',std,unit,'Block standard deviation as printed; '+source);continue
        m=re.fullmatch(r'curv -- calculation type:\s*(\w+)',line)
        if m:
            if m[1]!='discrete':issue(rel,'CURV_CALCULATION_TYPE_REVIEW',line)
            continue
        m=re.fullmatch(rf'curv -- (Folding Index \(FI\)|Intrinsic Curvature Index - (?:positive|negative|natural)\s*\(ICI[pnt]\)):\s*({NUM})',line,re.I)
        if m:
            name,raw=m.groups();put(i,'Summary',re.search(r'\(([^)]+)\)',name)[1],raw,'NA',name);continue
        m=re.fullmatch(rf'Mean across 10 curvatures:\s*({NUM})\s*\+\-\s*({NUM})',line,re.I)
        if m:put(i,'Summary','Across10Mean',m[1]);put(i,'Summary','Across10StdDev',m[2]);continue
        if not block or not line.startswith(prefix+' '):error(i,line);continue
        key,sep,val=line[len(prefix)+1:].partition(':');val=val.strip()
        if not sep:error(i,line);continue
        if key=='Curvature Calculation Type':
            if val!='discrete':issue(rel,'CURV_CALCULATION_TYPE_REVIEW',line)
            continue
        if key in ('Min','Max'):
            m=re.fullmatch(rf'({NUM})\s+at vertex\s+(\d+)',val,re.I)
            if m:put(i,block,key,m[1],unit,key+' of same block');put(i,block,key+'VertexIndex',m[2],'unitless','Vertex index (not a biological count)');continue
        if key=='Mean Vertex Separation (Whole Surface)':
            m=re.fullmatch(rf'({NUM})\s*\+\-\s*({NUM})\s+mm',val,re.I)
            if m:put(i,block,'VertexSeparationMean',m[1],'mm',key);put(i,block,'VertexSeparationStd',m[2],'mm',key);continue
        if key in ('Total Surface Area','Average Vertex Area (Whole Surface)','Total Number of Vertices'):
            name={'Total Surface Area':'TotalSurfaceArea','Average Vertex Area (Whole Surface)':'AverageVertexArea','Total Number of Vertices':'TotalVertices'}[key]
            u='unitless' if key=='Total Number of Vertices' else 'mm^2';m=re.fullmatch(rf'({NUM})'+('' if u=='unitless' else r'\s+mm\^2'),val,re.I)
            if m:put(i,block,name,m[1],u,key);continue
        m=re.fullmatch(r'(Mean |AreaNorm )?(Natural|Rectified|Positive|Negative) Surface Integral',key)
        if m:
            scale=(m[1] or '').strip();name=scale+m[2]+'SurfaceIntegral'
            if not scale:
                if re.fullmatch(NUM,val,re.I):put(i,block,name,val,'NA',key);continue
            else:
                x=re.fullmatch(rf'({NUM})\s+across\s+({NUM})\s+\(({NUM})%\)\s+(vertices|mm\^2)',val,re.I)
                if x:
                    raw,denom,pct,du=x.groups();put(i,block,name,raw,'NA',key);put(i,block,name+'Support',denom,'unitless' if du=='vertices' else 'mm^2','Support as printed');put(i,block,name+'SupportPct',pct,'%', 'Percent support as printed');continue
        error(i,line)
    expected={'Raw_curv','Raw_sulc','K','H','k1','k2','S','C','BE','FI'}
    if seen!=expected:bad+=1;issue(rel,'CURV_BLOCK_COVERAGE',str(sorted(expected-seen)))
    return rows,count,bad,'NA','PARTIAL' if bad and count else 'UNPARSED' if bad or not count else 'PARSED'
