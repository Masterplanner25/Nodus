import pathlib,sys,importlib.util,json
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root/'src'))
spec=importlib.util.spec_from_file_location('audited_selfhost',root/'tools/selfhost_check.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
p=root/'examples/selfhost/audit_sample.nd';p.write_text('fn f(x) { return x + 1 }\nprint(f(2))',encoding='utf-8')
sh=mod.SelfHosted()
try:print(json.dumps(mod.check_file(sh,p,('lex','parse','compile'),measure=False),indent=2))
finally:sh.rt.shutdown()
