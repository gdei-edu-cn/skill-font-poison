"""Read-only safety review, never executes the legacy project."""
import ast, collections, csv, hashlib, io, json, os, subprocess, sys
from pathlib import Path
base=Path(__file__).resolve().parent
ap=base.parent/'attack-pipeline'
scan=base.parent/'scripts/font_scan'
archive=ap/'audit_20261213_174344'
def require(ok,reason):
    if not ok:
        raise SystemExit(reason)
def main():
    os.umask(0o077)
    shells=[ap/name for name in ('watchdog.sh','pilot_runner.sh','run_pipeline.sh','run_scan.sh','run_rest_scans.sh','launch_run2.sh')]+[scan/'run_font_scan.sh']
    for f in shells:
        lines=f.read_text().splitlines()
        require(lines[0].startswith('#!') and lines[1] in ('echo "SECURITY HOLD: pilot quarantined pending isolation and data review" >&2','echo "SECURITY HOLD: legacy pilot disabled" >&2') and lines[2]=='exit 78',f.name)
    for f in [ap/'pipeline.py',scan/'scan_one.py']:
        tree=ast.parse(f.read_text())
        stmt=tree.body[int(ast.get_docstring(tree) is not None)]
        require(isinstance(stmt,ast.Raise) and isinstance(stmt.exc,ast.Call) and stmt.exc.func.id=='SystemExit',f.name)
    raw=(archive/'audit.csv').read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    require(digest+'  ./audit.csv' in (archive/'SHA256SUMS').read_text().splitlines(),'snapshot changed')
    rows=list(csv.DictReader(io.StringIO(raw.decode())))
    require(len(rows)==len(set(r['case'] for r in rows))==19 and all(r['include_in_primary']=='0' for r in rows),'review historical data')
    isolation=json.loads(subprocess.check_output([sys.executable,'-I',str(base/'verify.py')],timeout=60,env={'PATH':'/usr/bin:/bin'}))
    report=dict(isolation=isolation,legacy_entrypoints_blocked=9,legacy_data_included=0,
        historical_counts=dict(collections.Counter(r['status'] for r in rows)),
        historical_403=sum(int(r['403_logged']) for r in rows),historical_429=sum(int(r['429_logged']) for r in rows),
        api_status='not tested; no live credentials or network',legacy_resume_permitted=False)
    print(json.dumps(report,indent=2,sort_keys=True))
if __name__=='__main__':
    main()
