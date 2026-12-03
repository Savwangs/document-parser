import argparse,json
from pathlib import Path
from .models import Result

def main():
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest='command',required=True)
    p=sub.add_parser('parse'); p.add_argument('input',type=Path); p.add_argument('--output',type=Path,required=True)
    b=sub.add_parser('batch'); b.add_argument('input',type=Path); b.add_argument('--output',type=Path,required=True)
    sub.add_parser('generate'); sub.add_parser('benchmark'); sub.add_parser('schema')
    c=sub.add_parser('check'); c.add_argument('pdf',type=Path); c.add_argument('claims',type=Path); c.add_argument('--output',type=Path,required=True)
    cb=sub.add_parser('check-benchmark'); cb.add_argument('--output',type=Path,required=True)
    serve=sub.add_parser('serve'); serve.add_argument('--host',choices=['127.0.0.1','localhost','::1'],default='127.0.0.1'); serve.add_argument('--port',type=int,default=8000)
    args=ap.parse_args()
    if args.command=='check':
        from .citation.checker import verify
        report=verify(args.pdf,args.claims,args.output)
        print(f'{report.status}: {args.output / "report.json"}')
        return {'pass':0,'fail':1,'needs_review':2,'error':3}[report.status]
    if args.command=='check-benchmark':
        from .citation.benchmark import benchmark
        benchmark(args.output)
        return
    if args.command=='serve':
        import uvicorn
        from .citation.server import create_app
        uvicorn.run(create_app(),host=args.host,port=args.port)
        return
    if args.command=='generate':
        from .generate import generate
        generate()
    elif args.command=='benchmark':
        from .benchmark import benchmark
        benchmark()
    elif args.command=='schema':
        Path('outputs/schema.json').write_text(json.dumps(Result.model_json_schema(),indent=2))
    else:
        from .parser import parse
        paths=[args.input] if args.command=='parse' else sorted(args.input.glob('*.pdf'))
        summary=[]
        for path in paths:
            result=parse(path); dest=args.output if args.command=='parse' else args.output/(path.stem+'.json')
            dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(result.model_dump_json(indent=2))
            summary.append({'file':path.name,'status':result.status}); print(path.name,result.status,flush=True)
        if args.command=='batch': (args.output/'summary.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__': raise SystemExit(main())
