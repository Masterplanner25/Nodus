import pathlib,json,csv,hashlib,subprocess,re
ROOT=pathlib.Path('C:/dev/Coding Language');OUT=pathlib.Path(__file__).parent;ART=OUT/'artifacts'
rows=list(csv.DictReader((ART/'files.csv').open(encoding='utf-8')));changed=[]
for r in rows:
 p=ROOT/r['path']
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:changed.append(r['path'])
def git(*args):return subprocess.check_output(['git','-c','safe.directory='+str(ROOT),'-C',str(ROOT),*args]).decode()
names=['EXECUTIVE_SUMMARY','REPOSITORY_INVENTORY','LANGUAGE_IDENTITY_AND_DESIGN','COMPILER_ARCHITECTURE','SELF_HOSTING_AND_BOOTSTRAP_AUDIT','INCREMENTAL_VERIFICATION_AUDIT','TESTING_AND_FORMAL_VERIFICATION','RUNTIME_ARCHITECTURE','STANDARD_LIBRARY_AND_ECOSYSTEM','TOOLING_AND_AGENT_INTEGRATION','DEVELOPMENT_HISTORY','TECHNICAL_DEBT_REGISTER','ARCHITECTURAL_RISK_REGISTER','RELEASE_AND_MATURITY_ASSESSMENT','EMPIRICAL_VALIDATION_REPORT','CLAIMS_VS_IMPLEMENTATION','EVIDENCE_LEDGER','AUDIT_COVERAGE','FINAL_ARCHITECTURAL_ASSESSMENT']
reports={n:dict(exists=(OUT/(n+'.md')).is_file(),words=len((OUT/(n+'.md')).read_text(encoding='utf-8').split())) for n in names}
ledger=(OUT/'EVIDENCE_LEDGER.md').read_text(encoding='utf-8');links=re.findall(r'https://github.com/Masterplanner25/Nodus/blob/([0-9a-f]+)/([^#)]+)#L(\d+)-L(\d+)',ledger);bad=[]
for sha,path,lo,hi in links:
 p=ROOT/path
 if not p.is_file() or not 1<=int(lo)<=int(hi)<=len(p.read_text(encoding='utf-8-sig',errors='replace').splitlines()):bad.append(path)
head=git('rev-parse','HEAD').strip();before=json.loads((ART/'inventory.json').read_text())['commit'];status=git('status','--porcelain=v1')
result=dict(target_commit=before,current_commit=head,tracked_files_checked=len(rows),changed_tracked_files=changed,source_links=len(links),invalid_source_links=bad,reports=reports,total_report_words=sum(v['words'] for v in reports.values()),status_after=status,scope='Original tracked working-tree bytes and HEAD. Authorized untracked audit output is allowed; Git metadata and pre-existing ignored state are not independently hashed.')
(ART/'integrity-final.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
exp=json.loads((ART/'experiments.json').read_text());(ART/'experiment-results.json').write_text(json.dumps(json.loads(exp['stdout']),indent=2),encoding='utf-8')
assert head==before and not changed and not bad and all(v['exists'] for v in reports.values())
print(json.dumps(result,indent=2))
