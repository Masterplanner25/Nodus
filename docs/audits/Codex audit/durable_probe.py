import sys,pathlib,os,json
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root/'src'));phase=sys.argv[2]
from nodus import NodusRuntime
from nodus_lang_workflow.runner import WorkflowFrameworkRunner,configure_default_workflow_runner
from nodus_lang_workflow.store import SQLiteWorkflowStore
store=SQLiteWorkflowStore(str(root/'durable-probe2.sqlite3'),claim_ttl_ms=100)
configure_default_workflow_runner(runner=WorkflowFrameworkRunner(store))
rt=NodusRuntime(project_root=str(root),timeout_ms=3000,max_steps=200000)
def mark(x):
 with (root/'durable-effects2.txt').open('a',encoding='utf-8') as f:f.write(str(x)+chr(10))
def crash():
 if phase=='crash':os._exit(23)
rt.register_function('mark',mark,arity=1);rt.register_function('crash',crash,arity=0)
src='fn worker() { mark("before"); checkpoint "a"; mark("between"); crash(); checkpoint "b"; mark("after") }\ndurable_spawn("audit-durable", worker, [])\nrun_loop()'
result=rt.run_source(src);print(json.dumps(result,default=str));rt.shutdown()

