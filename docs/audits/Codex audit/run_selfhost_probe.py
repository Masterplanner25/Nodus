import pathlib,subprocess,sys,os,json
out=pathlib.Path(__file__).parent;root=out/'artifacts/disposable';env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC')};env.update(HOME=str(root),USERPROFILE=str(root),TEMP=str(root),TMP=str(root),NODUS_RUN_STATE_ROOT=str(root/'state'))
cmd=[sys.executable,'-I','-S','-B',str(out/'selfhost_probe.py'),str(root)]
try:
 p=subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=30);r=dict(command=cmd,exit=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'))
except subprocess.TimeoutExpired as e:r=dict(command=cmd,timeout=30,stdout=str(e.stdout),stderr=str(e.stderr))
(out/'artifacts/selfhost-experiment.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print(json.dumps(r,indent=2))
