import pathlib,os,sys,subprocess,json,time
out=pathlib.Path(__file__).parent;root=out/'artifacts/disposable';env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC')};env.update(HOME=str(root),USERPROFILE=str(root),TEMP=str(root),TMP=str(root),NODUS_RUN_STATE_ROOT=str(root/'state'))
records=[]
for phase in ('crash','resume'):
 cmd=[sys.executable,'-I','-S','-B',str(out/'durable_probe.py'),str(root),phase]
 try:
  p=subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=10);records.append(dict(phase=phase,command=cmd,exit=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace')))
 except Exception as e:records.append(dict(phase=phase,error=str(e)))
 time.sleep(.3)
log=root/'durable-effects2.txt';result=dict(records=records,effects=log.read_text() if log.exists() else None)
(out/'artifacts/durable-experiment.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

