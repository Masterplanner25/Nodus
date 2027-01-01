import pathlib, sys, os, json, threading, platform
COPY=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(COPY/'src'))
def guard(event,args):
 if event in ('socket.connect','socket.bind','subprocess.Popen','os.system'):raise PermissionError('Audit probe forbids network and subprocess effects')
sys.addaudithook(guard)
from nodus import NodusRuntime, __version__
from nodus.runtime import bytecode_cache as bc
from nodus.runtime.module import ModuleBytecode
results=[]
def probe(name,fn):
 try:results.append(dict(id=name,result=fn()))
 except Exception as e:results.append(dict(id=name,error=type(e).__name__+': '+str(e)))
def run(src,compiled=True,opt=True):
 rt=NodusRuntime(project_root=str(COPY),compile_functions=compiled,max_steps=200000,timeout_ms=3000)
 try:return rt.run_source(src,optimize=opt)
 finally:rt.shutdown()
probe('arithmetic',lambda:run('print(2 + 3 * 4)'))
probe('undefined',lambda:run('print(missing)'))
probe('type_error',lambda:run('fn f(x: int) -> int { return x }\nprint(f("text"))'))
probe('closure',lambda:run('fn outer(x) { return fn(y) { return x + y } }\nlet f = outer(7)\nprint(f(4))'))
probe('missing_dependency',lambda:run('workflow W { step a after missing { print(1) } }'))
probe('cycle',lambda:run('workflow W { step a after b { print(1) } step b after a { print(2) } }'))
probe('environment_denial',lambda:run('print(env_get("PATH"))'))
source='fn add(x) { return x + 1 }\nlet n = 0\nwhile (n < 50) { n = add(n) }\nprint(n)'
probe('engine_matrix',lambda:[dict(compiled=c,opt=o,result=run(source,c,o)) for c,o in ((False,False),(False,True),(True,False),(True,True))])
def cache_checks():
 p=COPY/'cache.nd';p.write_text('print 1',encoding='utf-8');unit=ModuleBytecode(code={'code':[('HALT',)]},functions={});bc.write_cached_bytecode(str(COPY),str(p),unit)
 hit=bc.load_cached_bytecode(str(COPY),str(p)) is not None
 stamp=p.stat().st_mtime_ns;p.write_text('print 2',encoding='utf-8');os.utime(p,ns=(stamp,stamp))
 same_mtime_miss=bc.load_cached_bytecode(str(COPY),str(p)) is None
 bc.write_cached_bytecode(str(COPY),str(p),unit);cp=pathlib.Path(bc.cache_path(str(COPY),str(p),stamp));cp.write_bytes(b'corrupt')
 corruption_miss=bc.load_cached_bytecode(str(COPY),str(p)) is None
 return dict(initial_hit=hit,same_mtime_edit_miss=same_mtime_miss,corrupt_miss=corruption_miss)
probe('cache_invalidation',cache_checks)
def cache_race():
 p=COPY/'race.nd';p.write_text('print 1');unit=ModuleBytecode(code={'code':[('HALT',)]},functions={});barrier=threading.Barrier(2);original=bc.os.replace;out=[]
 def replace(a,b):barrier.wait(timeout=3);return original(a,b)
 def worker():
  try:bc.write_cached_bytecode(str(COPY),str(p),unit);out.append('ok')
  except Exception as e:out.append(type(e).__name__+': '+str(e))
 saved_stamp=bc.source_mtime_ns; fixed_stamp=p.stat().st_mtime_ns; bc.source_mtime_ns=lambda unused: fixed_stamp; bc.os.replace=replace
 try:
  threads=[threading.Thread(target=worker) for _ in range(2)]
  for t in threads:t.start()
  for t in threads:t.join(5)
 finally:bc.os.replace=original; bc.source_mtime_ns=saved_stamp
 return dict(outcomes=out,forced_interleaving='Both writers reach replace after writing their shared .tmp file; stdlib replace otherwise unchanged')
probe('cache_concurrent_writers',cache_race)
from nodus.runtime.time_source import VirtualTimeSource
from nodus.frontend.lexer import tokenize
from nodus.frontend.parser import Parser
from nodus.tooling.analyzer import analyze_program
probe('static_type_analysis',lambda:analyze_program(Parser(tokenize('let x: int = "hello"')).parse()))
probe('cycle_execution',lambda:run('workflow W { step a after b { print(1) } step b after a { print(2) } }\nprint(run_workflow(W))'))
def vclock():
 clock=VirtualTimeSource(100);clock.wait(.8);return dict(start=100,after_wait=clock.now_ms())
probe('virtual_clock',vclock)
print(json.dumps(dict(version=__version__,python=sys.version,platform=platform.platform(),source_copy=str(COPY),results=results),default=str,indent=2))



