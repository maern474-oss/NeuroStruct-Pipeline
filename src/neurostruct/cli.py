"""Command-line entry points; computation is explicit."""
import argparse, sys

def main():
    commands={'inventory':'inventory','scans':'scans','ingest':'ingest','doctor':'recon','recon':'recon','stats':'extract_stats','qc':'visual_qc','screen':'screen','database':'database'}
    parser=argparse.ArgumentParser(description='NeuroStruct Pipeline (experimental)')
    parser.add_argument('command',choices=commands); parser.add_argument('arguments',nargs=argparse.REMAINDER)
    a=parser.parse_args(); from importlib import import_module
    sys.argv=[f'neurostruct {a.command}']+(['doctor'] if a.command=='doctor' else [])+a.arguments
    return import_module('.'+commands[a.command],__package__).main()
if __name__=='__main__': sys.exit(main())
