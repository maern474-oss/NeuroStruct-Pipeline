"""Manifest validation and immutable output directories."""
import csv, hashlib, os, re
from pathlib import Path

SAFE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$')

def read_csv(path, required):
    with open(path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        headers=reader.fieldnames or []
        if not headers or any(not h or h!=h.strip() for h in headers) or len(headers)!=len(set(headers)):
            raise ValueError('Empty, duplicate or padded CSV header')
        if not set(required) <= set(headers):
            raise ValueError(f'Missing columns: {set(required)-set(reader.fieldnames or [])}')
        rows = list(reader)
        if any(None in r or any(v is None for v in r.values()) for r in rows):
            raise ValueError('CSV row width mismatch')
    if not rows: raise ValueError('Empty manifest')
    return rows

def write_csv(path, rows, fields):
    with open(path, 'x', encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f, fieldnames=fields, extrasaction='ignore'); w.writeheader(); w.writerows(rows)

def token(x):
    if not SAFE.fullmatch(x or '') or x in ('.','..','fsaverage'): raise ValueError(f'Unsafe identifier: {x!r}')
    return x

def read_products(path):
    rows=read_csv(path,['dataset','site','subject_id','visit','path']); seen=set(); keys=set()
    for r in rows:
        for k in ('dataset','site','subject_id','visit'): token(r[k])
        if not r['path'].strip(): raise ValueError('Empty product path')
        p=Path(r['path']).expanduser(); p=p if p.is_absolute() else Path(path).resolve().parent/p
        p=p.resolve(strict=True); token(p.name)
        if not p.is_dir(): raise ValueError(f'Not a directory: {p}')
        key=(r['dataset'],p.name)
        if p in seen or key in keys: raise ValueError(f'Duplicate product/path: {p}')
        seen.add(p);keys.add(key);r['path']=str(p)
    return rows

def new_output(path, sources):
    out=Path(path).expanduser().resolve()
    for source in sources:
        p=Path(source).resolve()
        if out==p or p in out.parents or out in p.parents: raise ValueError(f'Output overlaps source: {p}')
    out.mkdir(parents=True,exist_ok=False)
    return out

def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
