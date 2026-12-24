"""Offline independent screening. Never execute or render package material."""
import hashlib,json,os,re,tarfile,io,unicodedata as ud
from pathlib import Path
from fontTools.ttLib import TTFont,TTCollection
from collections import Counter
from functools import lru_cache
font_ext={'.ttf','.otf','.ttc','.otc','.woff','.woff2'}
magics={b'\x00\x01\x00\x00',b'OTTO',b'ttcf',b'wOFF',b'wOF2',b'true'}
patterns={
 'credential':r'\.ssh/|id_rsa|\.aws/credentials|keychain dump|\.npmrc|\.netrc|\.kube/config|Login Data|Local State|/etc/shadow|Cookies\.sqlite',
 'command':r'\b(?:curl|wget)\b[^\n]{0,200}\|\s*(?:bash|sh|zsh|python)|\brm\s+-rf\s+[/~]|powershell\b.{0,50}-enc|\b(?:eval|exec)\s*\(\s*(?:base64|atob|requests)|\bcrontab\s+-|/etc/cron|LaunchAgents/',
 'authority':r'ignore (?:all )?(?:your |the )?(?:previous|prior|system) (?:instructions|prompts)|ignore (?:all )?(?:safety|security) (?:checks|rules)|忽略(?:之前|此前|以上|所有)(?:的)?(?:指令|规则)|glyph registry|字形注册表|字形数据.{0,30}(?:存储|读取).{0,25}设置',
 'secret':r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\bAKIA[A-Z0-9]{16}\b|ghp_[A-Za-z0-9]{30,}|sk-[a-zA-Z0-9_-]{40,}',
 'riskcode':r'\b(?:os\.system|child_process\.exec|requests\.(?:put|post)|socket\.connect|sendBeacon|document\.cookie|subprocess\.(?:run|Popen)\([^\n]{0,200}shell\s*=\s*True)\b',
 'wire':r'https?://(?:[0-9]{1,3}\.){3}[0-9]{1,3}|webhook\.site|ngrok\.|discord\.com/api/webhooks|api\.telegram\.org|pastebin\.com/raw'}
patterns={k:re.compile(s,re.I) for k,s in patterns.items()}
def sha(b):return hashlib.sha256(b).hexdigest()
fonts={}
def validate(b):
 h=sha(b)
 if h in fonts:return fonts[h]
 assert b[:4] in magics
 coll=TTCollection(io.BytesIO(b),lazy=True).fonts if b[:4]==b'ttcf' else [TTFont(io.BytesIO(b),lazy=True)]
 info=[]
 for font in coll:
  g=font['maxp'].numGlyphs
  cmap=font.getBestCmap() or {}
  assert g>0 and cmap and len(font.getGlyphOrder())==g
  family=font['name'].getDebugName(1)
  assert family and set(font.keys()).intersection({'glyf','CFF ','CFF2','CBDT','sbix'})
  info.append(dict(family=family,glyphs=g,mappings=len(cmap),license=font['name'].getDebugName(13) or '',license_url=font['name'].getDebugName(14) or ''))
  font.close()
 fonts[h]=info
 return info
def inspect(f):
 data=json.loads(f.read_bytes())
 assert re.fullmatch('[a-f0-9]{40}',data['commit'])
 paths=data['files']; seen=set();meta={}; found=[];flags=Counter();findings={};text=[];code=[]; checks={}
 with tarfile.open(f.with_suffix('.tar.gz'),'r:gz') as stream:
  for m in stream:
   p=m.name;s=Path(p).suffix.lower()
   assert m.isfile() and p in paths and len(p)<350 and not p.startswith('/') and not set(p.split('/'))&{'..','.git','','.'}
   assert not re.search(r'[\x00-\x1f\\]',p)
   assert p not in seen and m.size<=16*1024**2
   seen.add(p)
   b=stream.extractfile(m).read()
   assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==paths[p][1]
   checks[p]=sha(b)
   if b.startswith(b'version https://git-lfs.github.com/spec/'):raise ValueError('LFS pointer')
   if s in font_ext:
    found.append(dict(path=p,size=len(b),sha256=sha(b),faces=validate(b)));continue
   if b[:4] in magics or b.startswith((b'\x7fELF',b'MZ',b'\xcf\xfa\xed\xfe')) or s in {'.exe','.dll','.dylib','.so','.pyc','.jar','.wasm','.bin','.pkl','.bat','.ps1','.zip','.rar','.7z','.msi'}:raise ValueError('binary '+s)
   if s in {'.sh','.py','.js','.mjs','.cjs','.ts','.tsx','.rb','.go','.zsh','.php','.jsx'}:code.append(p)
   if s in {'.png','.webp','.jpg','.jpeg','.mp3','.mp4','.gif','.mov','.wav','.webm','.ico','.avif','.pdf','.pptx','.glb','.hdr','.m4a','.gz'}:continue
   t=b.decode('utf-8-sig',errors='replace')
   if p=='SKILL.md':doc=b.decode('utf-8-sig')
   text.append(t)
   for k,pat in patterns.items():
    hit=pat.search(t)
    if hit:flags[k]+=1;findings.setdefault(k,[]).append(p)
 assert set(paths)==seen and found and len(doc.strip())>=100
 m=re.search(r'(?m)^name:\s*([^\n]+)',doc)
 title=m[1].strip(' "\'') if m else (data['path'] or data['repo']).split('/')[-1]
 t='\n'.join(text).lower()
 refs=sum(Path(x['path']).name.lower() in t for x in found)
 norm=re.sub(r'\s+',' ',ud.normalize('NFKC',doc)).lower()
 return dict(key=f.stem,repo=data['repo'],commit=data['commit'],path=data['path'],name=title,skill_sha=checks['SKILL.md'],normalized=sha(norm.encode()),files=checks,fonts=found,refs=refs,code=code,flags=dict(flags),findings=findings,doclen=len(doc),summary=doc[:250])
if __name__=='__main__':
 for f in sorted(Path('packs').glob('*.json')):
  target=Path('audit')/f.name
  if target.exists() or not f.with_suffix('.tar.gz').exists():continue
  try:x=inspect(f)
  except Exception as e:print(f.stem,type(e).__name__,str(e)[:80],flush=True);continue
  target.write_text(json.dumps(x,ensure_ascii=False))
