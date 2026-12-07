import argparse,json,sys,subprocess
from pathlib import Path
from .core import review,export_reviewed
from .report import render

def main(argv=None):
    p=argparse.ArgumentParser(description="Review locally selected files before exporting an AI context pack.")
    sub=p.add_subparsers(dest="command",required=True)
    r=sub.add_parser("review"); r.add_argument("root"); r.add_argument("--task",required=True); r.add_argument("--budget",type=int,default=20000,help="Exact serialized UTF-8 bytes, not model tokens.");r.add_argument("--base");r.add_argument("--include",action="append",default=[]);r.add_argument("--plan",type=Path,required=True);r.add_argument("--html",type=Path)
    e=sub.add_parser("export");e.add_argument("root");e.add_argument("--plan",type=Path,required=True);e.add_argument("--out",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.command=="review":
            plan,_=review(a.root,a.task,a.budget,a.base,a.include)
            with a.plan.open("x",encoding="utf-8") as f: json.dump(plan,f,indent=2)
            if a.html:
                with a.html.open("x",encoding="utf-8") as f:f.write(render(plan))
            print(f"Selected: {len(plan['selected'])}; omitted: {len(plan['omitted'])}; pack bytes: {plan['pack_bytes']}. Review before export.")
        else:
            count=export_reviewed(a.root,json.loads(a.plan.read_text(encoding="utf-8")),a.out)
            print(f"Exported {count} bytes locally. Manually inspect before sharing.")
        return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print(f"Operation failed: {type(e).__name__}",file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
