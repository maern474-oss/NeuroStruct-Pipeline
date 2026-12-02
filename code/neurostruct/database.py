"""Strict visit-level phenotype linkage without numeric-ID coercion or silent row loss."""
import argparse
from collections import Counter
from .common import read_csv,write_csv

KEY=['dataset','site','subject_id','visit']

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--metrics',required=True);p.add_argument('--phenotype',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    cols=['Dataset','Site','Subject_ID','Visit','Product_Name','Product_Path'];m=read_csv(a.metrics,cols);ph=read_csv(a.phenotype,KEY)
    def pk(r):return tuple(r[c] for c in KEY)
    def mk(r):return tuple(r[c] for c in cols[:4])
    if any(not all(v.strip() for v in pk(r)) for r in ph):raise ValueError('Missing phenotype key')
    if any(not all(v.strip() for v in mk(r)) for r in m):raise ValueError('Missing metrics key')
    if len({pk(r) for r in ph})!=len(ph):raise ValueError('Duplicate phenotype visit key; reconcile explicitly')
    pmap={pk(r):r for r in ph};counts=Counter(mk(r) for r in m)
    if any(n>1 for n in counts.values()):raise ValueError('Multiple products per visit; select explicitly before joining')
    extra=[c for c in ph[0] if c not in KEY];out=[]
    derived={'phenotype_match','research_decision'} | {'phenotype__'+c for c in extra}
    if derived.intersection(m[0]):raise ValueError('Output columns already exist; use unlinked metrics')
    for r in m:
        k=mk(r);q=pmap.get(k,{});out.append({**r,'phenotype_match':'MATCHED' if q else 'UNMATCHED','research_decision':'UNDECIDED',**{'phenotype__'+c:q.get(c,'') for c in extra}})
    write_csv(a.output,out,list(out[0]));print(f'Metrics {len(m)}, matched {sum(mk(r) in pmap for r in m)}, phenotype-only {len(set(pmap)-set(counts))}; no row silently dropped')
