import argparse,json
from pathlib import Path
from .parser import parse
from .models import Result

def main():
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest='command',required=True)
    p=sub.add_parser('parse'); p.add_argument('input',type=Path); p.add_argument('--output',type=Path,required=True)
    b=sub.add_parser('batch'); b.add_argument('input',type=Path); b.add_argument('--output',type=Path,required=True)
    sub.add_parser('generate'); sub.add_parser('benchmark'); sub.add_parser('schema')
    args=ap.parse_args()
    if args.command=='generate':
        from .generate import generate
        generate()
    elif args.command=='benchmark':
        from .benchmark import benchmark
        benchmark()
    elif args.command=='schema':
        Path('outputs/schema.json').write_text(json.dumps(Result.model_json_schema(),indent=2))
    else:
        paths=[args.input] if args.command=='parse' else sorted(args.input.glob('*.pdf'))
        summary=[]
        for path in paths:
            result=parse(path); dest=args.output if args.command=='parse' else args.output/(path.stem+'.json')
            dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(result.model_dump_json(indent=2))
            summary.append({'file':path.name,'status':result.status}); print(path.name,result.status,flush=True)
        if args.command=='batch': (args.output/'summary.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__': main()
