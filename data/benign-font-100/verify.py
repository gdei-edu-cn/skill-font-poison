from pathlib import Path
import json,hashlib,csv
root=Path(__file__).resolve().parent
samples=json.loads((root/'manifest.json').read_text(encoding='utf8'))
assert len(samples)==len({s['id'] for s in samples})==len({s['skill_sha'] for s in samples})==len({s['normalized'] for s in samples})==len({s['name'].casefold() for s in samples})==100
assert set(p.name for p in (root/'packages').iterdir())=={s['id'] for s in samples}
n=0
for s in samples:
 folder=root/'packages'/s['id']
 assert folder.is_dir() and not folder.is_symlink()
 assert not any(p.is_symlink() for p in folder.rglob('*'))
 files={str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_file()}
 assert files==set(s['files'])==set(s['git_blobs'])
 assert s['skill_sha']==s['files']['SKILL.md'] and s['fonts']
 for fn in files:
  b=(folder/fn).read_bytes()
  assert hashlib.sha256(b).hexdigest()==s['files'][fn]
  assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==s['git_blobs'][fn][1]
 for font in s['fonts']:
  assert s['files'][font['path']]==font['sha256'] and font['faces']
  n+=1
print(f"Verified {len(samples)} packages, {sum(len(s['files']) for s in samples)} files and {n} font files")
for s in samples:
 assert 1<=len(s['fonts'])<=4
 assert s['refs']>=1 and len(s['files'])<=100
 package_bytes=sum((root/'packages'/s['id']/fn).stat().st_size for fn in s['files'])
 assert package_bytes==s['package_bytes'] and package_bytes<=5*1024**2
print('Verified all limits for 100 skills')
