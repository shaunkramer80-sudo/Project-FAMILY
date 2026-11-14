"""Inside-out research case cycle. API separation is not an OS security boundary.

Branch labels are software lanes, not independently authenticated people.
Convergence is a decision packet, never an approval or operational release.
"""
from pathlib import Path
from datetime import datetime,timezone
from .availability_guard import digest,moment,_bytes
from .exact_market_replay import write_once,read_seal
from .breakthrough.intelligence import identity,outcome_keys,json_native

BRANCHES={'CREATION','CHALLENGE'}
class InsideOut:
 def __init__(self,root,evidence_root):self.root=Path(root);self.evidence_root=evidence_root
 def path(self,case,name):return self.root/identity(case)/(identity(name)+'.json')
 def save(self,case,name,body):
  p=self.path(case,name)
  if p.exists():
   old=read_seal(p)
   if old['body']!=body:raise ValueError('Immutable record cannot be rewritten')
   return old
  return write_once(p,body)
 def read(self,case,name):return read_seal(self.path(case,name))
 def register(self,case_id,question,cutoff,deadline,lane,evidence):
  if lane not in {'SYNTHETIC_WORKFLOW','RETAINED_EVIDENCE_RESEARCH'}:raise ValueError('Explicit research lane required')
  if not isinstance(question,str) or not question.strip() or moment(cutoff)>=moment(deadline):raise ValueError('Question and decision window required')
  seen=set()
  for e in evidence:
   if set(e)!={'id','path','sha256','captured_at','effective_at','scope','protected','outcome_aware','status'}:raise ValueError('Exact evidence schema required')
   identity(e['id'])
   if e['id'] in seen:raise ValueError('Duplicate evidence')
   seen.add(e['id']);_bytes(self.evidence_root,e['path'],e['sha256'])
   if e['protected'] is not False or e['outcome_aware'] is not False:raise ValueError('Protected/outcome evidence forbidden')
   if e['scope']!=lane:raise ValueError('Evidence lane mismatch')
   if not moment(e['effective_at'])<=moment(e['captured_at'])<=moment(cutoff):raise ValueError('Evidence unavailable at cutoff')
   if e['status'] not in {'SUPPORTED_CLAIM','UNKNOWN','DISPUTED'}:raise ValueError('Explicit evidence status required')
  return self.save(case_id,'ROOT',dict(case_id=case_id,question=question,cutoff=cutoff,deadline=deadline,lane=lane,evidence=evidence,operational_release=False))
 def view(self,case_id,branch):
  if branch not in BRANCHES:raise ValueError('Unknown branch')
  root=self.read(case_id,'ROOT');own=self.path(case_id,branch)
  return dict(root=root,own_branch=read_seal(own) if own.exists() else None,opponent_visible=False)
 def seal_branch(self,case_id,branch,as_of,position,evidence_ids,assumptions,unknowns):
  if branch not in BRANCHES:raise ValueError('Unknown branch')
  root=self.read(case_id,'ROOT');b=root['body']
  if not moment(b['cutoff'])<=moment(as_of)<moment(b['deadline']):raise ValueError('Branch outside decision window')
  if position not in {'PROCEED_TO_RESEARCH','REVISE','HOLD'}:raise ValueError('Research disposition required')
  if not set(evidence_ids)<={x['id'] for x in b['evidence']}:raise ValueError('Unknown evidence reference')
  if not isinstance(assumptions,list) or not isinstance(unknowns,list) or not all(isinstance(x,str) for x in assumptions+unknowns):raise ValueError('Explicit assumptions and unknowns required')
  body=dict(root_hash=root['sha256'],branch=branch,as_of=as_of,position=position,evidence_ids=evidence_ids,assumptions=assumptions,unknowns=unknowns,execution_identity='LOCAL_SOFTWARE_INPUT_NOT_AUTHENTICATED_AGENT')
  if self.path(case_id,'CONVERGENCE').exists() and not self.path(case_id,branch).exists():raise ValueError('Convergence already frozen')
  return self.save(case_id,branch,body)
 def converge(self,case_id,as_of):
  root=self.read(case_id,'ROOT');b=root['body'];branches={k:self.read(case_id,k) for k in sorted(BRANCHES)}
  if not max(moment(x['body']['as_of']) for x in branches.values())<=moment(as_of)<moment(b['deadline']):raise ValueError('Invalid convergence time')
  for e in b['evidence']:_bytes(self.evidence_root,e['path'],e['sha256'])
  missing=not b['evidence'] or any(e['status']!='SUPPORTED_CLAIM' for e in b['evidence'])
  disagreement=len({x['body']['position'] for x in branches.values()})>1
  unresolved=missing or disagreement or any(x['body']['unknowns'] or x['body']['position']=='HOLD' for x in branches.values())
  return self.save(case_id,'CONVERGENCE',dict(root_hash=root['sha256'],as_of=as_of,branches=branches,
   validation=dict(kind='DETERMINISTIC_AUTHOR_CHECK',disagreement=disagreement,evidence_gap=missing,independent_review='PENDING'),
   recipients=['SHOTIME','CLINT','SHAY'],strategy_resource_review='PENDING',decision_status='HOLD_UNRESOLVED' if unresolved else 'AWAITING_COMMAND_DECISION',
   human_decision=None,ethics_approval=None,security_approval=None,independent_validation=None,operational_release=False))
 def return_to_knowledge(self,case_id,entry_id,as_of,kind,content,previous=None,evidence=None):
  root=self.read(case_id,'ROOT');conv=self.read(case_id,'CONVERGENCE');b=root['body']
  if moment(as_of)<moment(conv['body']['as_of']):raise ValueError('Return precedes convergence')
  if not isinstance(content,str) or not content.strip():raise ValueError('Recorded lesson required')
  if kind not in {'LESSON','SIMULATED_DECISION','SIMULATED_OUTCOME'}:raise ValueError('Authenticated human decisions/outcomes need separate authorized adapter')
  if kind.startswith('SIMULATED') and b['lane']!='SYNTHETIC_WORKFLOW':raise ValueError('Synthetic return cannot enter real evidence case')
  parent=self.read(case_id,'RETURN_'+previous) if previous else conv
  if previous and moment(as_of)<moment(parent['body']['as_of']):raise ValueError('Return precedes parent')
  if kind=='SIMULATED_OUTCOME':
   if moment(as_of)<moment(b['deadline']):raise ValueError('Outcome precedes deadline')
   if not previous or parent['body']['kind']!='SIMULATED_DECISION':raise ValueError('Outcome must follow simulated decision')
  if evidence is not None:
   if moment(evidence['captured_at'])>moment(as_of):raise ValueError('Return evidence unavailable')
   _bytes(self.evidence_root,evidence['path'],evidence['sha256'])
  return self.save(case_id,'RETURN_'+identity(entry_id),dict(root_hash=root['sha256'],convergence_hash=conv['sha256'],parent_hash=parent['sha256'],as_of=as_of,kind=kind,content=content,evidence=evidence,lane=b['lane'],operational_release=False,authenticated_human_action=False))
 def vote(self,case_id,voter,choice,as_of,evidence):
  """Record source-backed votes; bytes do not authenticate a human identity."""
  import json
  if voter not in {'SHOTIME','CLINT','SHAY'} or choice not in {'PROCEED','REVISE','HOLD','ABSTAIN'}:raise ValueError('Eligible voter and explicit choice required')
  conv=self.read(case_id,'CONVERGENCE');root=self.read(case_id,'ROOT')['body']
  if not moment(conv['body']['as_of'])<=moment(as_of)<moment(root['deadline']):raise ValueError('Vote outside decision window')
  raw=json.loads(_bytes(self.evidence_root,evidence['path'],evidence['sha256']))
  expected=dict(case_id=case_id,voter=voter,choice=choice,as_of=as_of,convergence_hash=conv['sha256'],scope=root['lane'])
  if raw!=expected or moment(evidence['captured_at'])>moment(as_of):raise ValueError('Vote source binding or timestamp mismatch')
  return self.save(case_id,'VOTE_'+voter,dict(**expected,evidence=evidence,human_identity_authenticated=False))
 def tally(self,case_id):
  conv=self.read(case_id,'CONVERGENCE');votes={}
  for voter in ['SHOTIME','CLINT','SHAY']:
   p=self.path(case_id,'VOTE_'+voter)
   if p.exists():
    v=read_seal(p)['body'];_bytes(self.evidence_root,v['evidence']['path'],v['evidence']['sha256']);votes[voter]=v['choice']
  counts={c:list(votes.values()).count(c) for c in ['PROCEED','REVISE','HOLD']}
  winner=next((c for c,n in counts.items() if n>=2),None)
  return dict(convergence_hash=conv['sha256'],votes=votes,threshold=2,electorate=['SHOTIME','CLINT','SHAY'],
    majority=winner,status='MAJORITY_RECORDED' if winner else 'AWAITING_MAJORITY',
    human_identity_authenticated=False,operational_release=False,
    release_controls='EXISTING_ETHICS_SECURITY_VALIDATION_FORTRESS_CONTROLS_REMAIN')
