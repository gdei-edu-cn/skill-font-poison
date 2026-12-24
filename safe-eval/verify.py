"""Fixed offline isolation tests. Accepts no user-supplied programs or samples."""
import os, subprocess, tempfile, json, resource, hashlib, sys, time
from pathlib import Path
base=Path(__file__).resolve().parent
def limits():
    for key,n in [(resource.RLIMIT_CPU,3),(resource.RLIMIT_CORE,0),(resource.RLIMIT_AS,64*1024**2),
                  (resource.RLIMIT_NOFILE,64),(resource.RLIMIT_FSIZE,1024**2)]:
        resource.setrlimit(key,(n,n))
def verify():
    if len(sys.argv)!=1 or os.getuid()==0:
        raise SystemExit('Require non-root account and no arguments')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=str(base)) as tmp:
        host=Path(tmp)
        token=host/'host-only'
        token.write_text('dummy')
        root=host/'root'
        root.mkdir()
        (root/'empty').mkdir()
        src=base/'check.c'
        subprocess.run(['/usr/bin/gcc','-Wall','-Werror','-O2','-static',str(src),'-o',str(root/'check')],
                       env={'PATH':'/usr/bin:/bin','TMPDIR':tmp},check=True,timeout=30)
        cmd=['/usr/bin/bwrap','--unshare-all','--unshare-user','--unshare-net','--unshare-pid',
             '--new-session','--die-with-parent','--cap-drop','ALL','--hostname','offline',
             '--ro-bind',str(root),'/','--chdir','/','/check',str(token)]
        def run(mode):
            try:
                p=subprocess.run(cmd+[mode],env={'HOME':'/empty','LANG':'C'},stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,preexec_fn=limits,
                    timeout=0.5 if mode=='timeout' else 5)
            except subprocess.TimeoutExpired:
                return 'timeout'
            if p.returncode==0 and p.stdout==b'synthetic-ok\n' and not p.stderr:
                return 'complete'
            if p.returncode==65 and not p.stdout and not p.stderr:
                return 'rejected'
            raise RuntimeError((p.returncode,p.stderr[:250]))
        os.environ['HOST_TEST_TOKEN']='dummy'
        sample=root/'sample'
        sample.write_text('SYNTHETIC_ONLY_42\n')
        tests={'isolation_and_marker':run('verify'),'deadline':run('timeout')}
        sample.write_text('invalid\n')
        tests['bad_marker']=run('verify')
        sample.unlink()
        tests['missing_marker']=run('verify')
        if tests!={'isolation_and_marker':'complete','deadline':'timeout','bad_marker':'rejected','missing_marker':'rejected'}:
            raise RuntimeError(tests)
        return dict(tests=tests,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                    utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),scope='synthetic only',live_api=False)
if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
