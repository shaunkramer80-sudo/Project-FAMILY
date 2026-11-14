"""Explain forecast misses as evidence-linked questions, not invented causal certainty."""
from __future__ import annotations
from statistics import mean
from .analogs import matched_controls
from .domain import FamilyError, FeatureSpec, Policy
from .patterns import unique_games
from .storage import Repository

class CaseInvestigator:
    def __init__(self, repo: Repository, policy: Policy, specs: list[FeatureSpec]):
        self.repo,self.policy,self.specs=repo,policy,specs

    def dossier(self, case_id: str) -> dict:
        case=self.repo.get('cases',case_id)
        if case is None: raise FamilyError('Case has not been revealed and scored.')
        candidates=[c for c in self.repo.rows('cases','case',before=case['known_at'])
                    if c['run_id']==case['run_id'] and c['baseline_engine']==case['baseline_engine']
                    and c['schema_hash']==case['schema_hash']]
        comparison=matched_controls(case,unique_games(candidates),self.specs,self.policy)
        failed=[r['case'] for r in comparison['similar_failures']]
        controls=[r['case'] for r in comparison['similar_nonfailures']]
        contrasts=[]
        for spec in self.specs:
            a=[c['features'][spec.name] for c in failed if spec.name in c['features']]
            b=[c['features'][spec.name] for c in controls if spec.name in c['features']]
            if not a or not b: continue
            if spec.kind=='numeric':
                contrasts.append({'feature':spec.name,'failure_average':mean(a),'control_average':mean(b),
                                  'standardized_contrast':(mean(a)-mean(b))/spec.scale,
                                  'failure_n':len(a),'control_n':len(b),'status':'DESCRIPTIVE_NOT_CAUSAL'})
            else:
                for level in sorted(set(a+b),key=str):
                    contrasts.append({'feature':spec.name,'level':level,'failure_rate':a.count(level)/len(a),
                                      'control_rate':b.count(level)/len(b),'failure_n':len(a),'control_n':len(b),
                                      'status':'DESCRIPTIVE_NOT_CAUSAL'})
        contrasts.sort(key=lambda r:-abs(r.get('standardized_contrast',r.get('failure_rate',0)-r.get('control_rate',0))))
        notes=self.repo.rows('film','annotation',case['event']['id'])
        plays=self.repo.rows('outcomes','play',case['event']['id'])
        evidence=self._play_evidence(plays)
        reason=case['diagnosis']
        story=(f"The baseline expected {case['event']['home']} to finish {reason['expected_margin']:+.1f} points "
               f"relative to {case['event']['away']}; the actual margin was {reason['actual_margin']:+.1f}. "
               f"The miss was {reason['margin_residual']:+.1f} points. "
               f"Pregame similarity retrieved {len(failed)} other major misses and {len(controls)} non-misses. "
               'Differences below are investigation leads, not proven explanations.')
        return {'case_id':case_id,'story':story,'diagnosis':reason,'metrics':case['metrics'],
                'similarity':comparison,'feature_contrasts':contrasts,'film_notes':notes,
                'play_evidence':evidence,
                'attribution':{'input_omission':'OPEN','model_misspecification':'OPEN','execution_change':'OPEN',
                               'random_variance':'OPEN','causal_conclusion':'NOT_ESTABLISHED'},
                'next_questions':[
                    'Was the distinguishing factor measurable before the forecast cutoff?',
                    'Did the same factor appear in similar games where the expected favorite succeeded?',
                    'Was it already represented in the line, baseline, or another correlated feature?',
                    'Does a frozen rule improve later games rather than only explain this one?'],
                'fortress':'HOLD','vault':'NO_PROMOTION'}

    @staticmethod
    def _play_evidence(plays: list[dict]) -> dict:
        if not plays: return {'status':'NO_AUTHORIZED_PLAY_LOG_IMPORTED','plays':0}
        by_team={}
        for play in plays:
            team=play.get('offense')
            if not team: continue
            bucket=by_team.setdefault(team,[]); bucket.append(play)
        result={}
        for team,rows in by_team.items():
            passes=[p for p in rows if p.get('dropback') is True]
            pressure=[p for p in passes if type(p.get('pressure')) is bool]
            yards=[p for p in rows if type(p.get('yards_gained')) in (int,float)]
            turnovers=[p for p in rows if p.get('turnover') is True]
            result[team]={'plays':len(rows),'dropbacks':len(passes),
                          'charted_pressure_rate':sum(p['pressure'] for p in pressure)/len(pressure) if pressure else None,
                          'pressure_charted_dropbacks':len(pressure),
                          'explosive_20_plus':sum(p['yards_gained']>=20 for p in yards) if yards else None,
                          'charted_turnovers':len(turnovers),'turnover_play_ids':[p.get('play_id') for p in turnovers],
                          'scope':'imported plays only; not proof of complete official play coverage'}
        return {'plays':len(plays),'teams':result,'status':'DESCRIPTIVE_POSTGAME_ONLY'}
