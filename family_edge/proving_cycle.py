"""FL26 immutable prospective pilot contracts and local outcome observations.

Preserves the distinction between an artifact observation, a customer outcome,
software checks and an independent review. No money or external operations.
"""
from pathlib import Path
from .availability_guard import moment, _bytes
from .breakthrough.intelligence import identity, json_native
from .exact_market_replay import write_once, read_seal

KINDS = {'LOCAL_ARTIFACT', 'CUSTOMER_OUTCOME'}

class ProvingCycle:
    def __init__(self, root, evidence_root):
        self.root=Path(root);self.evidence_root=Path(evidence_root)

    def path(self, trial_id, name):
        return self.root/identity(trial_id)/(identity(name)+'.json')

    def freeze(self, trial_id, as_of, deadline, baseline, candidate, criteria, sources):
        if moment(as_of)>=moment(deadline) or not baseline or not candidate:
            raise ValueError('Prospective deadline and explicit alternatives required')
        if (not isinstance(criteria,list) or not criteria or len(set(criteria))!=len(criteria)
                or any(not isinstance(c,str) or not c.strip() for c in criteria)):
            raise ValueError('Unique measurable success criteria required')
        if not sources or len({s['id'] for s in sources})!=len(sources):
            raise ValueError('Unique source pins required')
        for s in sources:
            if s['protected'] is not False or s['outcome_aware'] is not False:
                raise ValueError('Protected or outcome-aware inputs forbidden')
            if not moment(s['effective_at'])<=moment(s['captured_at'])<=moment(as_of):
                raise ValueError('Source unavailable at freeze')
            _bytes(self.evidence_root,s['path'],s['sha256'])
        body=dict(trial_id=trial_id,as_of=as_of,deadline=deadline,
                  baseline=baseline,candidate=candidate,criteria=criteria,sources=sources,
                  lane='PROSPECTIVE_INTERNAL_PILOT',probability=None,
                  independent_review='PENDING',operational_release=False)
        if not json_native(body):raise ValueError('Finite JSON contract required')
        return self._save(trial_id,'CONTRACT',body)

    def _save(self, trial_id, name, body):
        path=self.path(trial_id,name)
        if path.exists():
            old=read_seal(path)
            if old['body']!=body:raise ValueError('Immutable trial record collision')
            return old
        return write_once(path,body)

    def observe(self,trial_id,observation_id,as_of,kind,artifacts,checks,real_outcome):
        contract=self.verify(trial_id);b=contract['body']
        if moment(as_of)<moment(b['as_of']):raise ValueError('Observation precedes freeze')
        if kind not in KINDS:raise ValueError('Explicit observation kind required')
        if set(checks)!=set(b['criteria']) or any(type(v)is not bool for v in checks.values()):
            raise ValueError('Every predeclared criterion must be observed')
        if real_outcome not in {'PENDING','OBSERVED_WITH_SOURCE'}:
            raise ValueError('Explicit real-world outcome status required')
        if kind=='LOCAL_ARTIFACT' and real_outcome!='PENDING':
            raise ValueError('Artifact completion cannot establish customer success')
        if kind=='CUSTOMER_OUTCOME' and real_outcome!='OBSERVED_WITH_SOURCE':
            raise ValueError('Customer observation must have an outcome source')
        if not artifacts:raise ValueError('Observed evidence required')
        for a in artifacts:
            if not moment(b['as_of'])<=moment(a['captured_at'])<=moment(as_of):
                raise ValueError('Artifact outside observation chronology')
            _bytes(self.evidence_root,a['path'],a['sha256'])
        body=dict(contract_sha256=contract['sha256'],as_of=as_of,kind=kind,
                  artifacts=artifacts,checks=checks,local_criteria_passed=all(checks.values()),
                  real_world_outcome=real_outcome,independent_review='PENDING',
                  predictive_lift='NOT_ESTABLISHED',operational_release=False)
        return self._save(trial_id,'OBS_'+identity(observation_id),body)

    def verify(self,trial_id):
        contract=read_seal(self.path(trial_id,'CONTRACT'))
        for s in contract['body']['sources']:
            _bytes(self.evidence_root,s['path'],s['sha256'])
        return contract

    def report(self,trial_id):
        contract=self.verify(trial_id);observations=[]
        for path in sorted(self.path(trial_id,'CONTRACT').parent.glob('OBS_*.json')):
            r=read_seal(path)
            if r['body']['contract_sha256']!=contract['sha256']:
                raise ValueError('Wrong trial observation lineage')
            for a in r['body']['artifacts']:
                _bytes(self.evidence_root,a['path'],a['sha256'])
            observations.append(r)
        return dict(contract=contract,observations=observations,
                    local_observations=len(observations),independently_validated_improvements=0,
                    full_system_proven=False,operational_release=False)
