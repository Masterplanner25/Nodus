import pathlib, subprocess, os, sys, json, shutil
ROOT=pathlib.Path('C:/dev/Coding Language'); OUT=ROOT/'docs/audits/Codex audit'; ART=OUT/'artifacts'; COPY=ART/'disposable'; COPY.mkdir(exist_ok=True)
tracked=subprocess.check_output(['git','-c','safe.directory='+str(ROOT),'-C',str(ROOT),'ls-files','-z']).decode().split(chr(0))
for rel in tracked:
 if rel.startswith(('src/','examples/selfhost/')):
  p=ROOT/rel
  if p.is_file():
   dest=COPY/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC','TEMP','TMP')}
env.update(HOME=str(COPY),USERPROFILE=str(COPY),TEMP=str(COPY),TMP=str(COPY),PYTHONDONTWRITEBYTECODE='1',NODUS_RUN_STATE_ROOT=str(COPY/'state'))
cmd=[sys.executable,'-I','-S','-B',str(OUT/'probes.py'),str(COPY)]
try:
 p=subprocess.run(cmd,cwd=COPY,env=env,capture_output=True,timeout=60)
 result=dict(command=cmd,exit=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'))
except subprocess.TimeoutExpired as e:result=dict(command=cmd,timeout=60,stdout=str(e.stdout),stderr=str(e.stderr))
(ART/'experiments.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
