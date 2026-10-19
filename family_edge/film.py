"""Timecoded film/PBP review workbench. No pretend automatic video understanding.

Analyst observations or an explicitly configured external media model can supply tags.
Postgame film remains in its own compartment and never becomes an old pregame fact.
"""
from __future__ import annotations
from pathlib import Path
import json
import subprocess
from .domain import FamilyError, digest, identifier, now, moment
from .storage import Repository

MECHANISMS = {
    'pass_protection': 'Protection breakdown, pressure source, personnel and adjusted protection calls.',
    'coverage_explosives': 'Coverage structure, receiver separation, busted assignments and explosive gains.',
    'early_down_failure': 'Run fits, negative plays, down-distance and manageable third-down opportunities.',
    'turnover_variance': 'Interception-worthy throws versus deflections, fumble opportunities and recovery luck.',
    'field_position': 'Returns, penalties, short fields, special teams and actual drive starting positions.',
    'personnel_usage': 'Available players versus actual usage, rotation changes, fatigue and role changes.',
    'red_zone': 'Goal-line personnel, short-yardage calls and red-zone finishing.',
    'tempo_game_state': 'Sequence of scoring, trailing-game pass volume and misleading time-of-possession narratives.'
}

class FilmDesk:
    def __init__(self, repo: Repository): self.repo=repo

    def queue(self, case: dict, analogs: dict) -> dict:
        key='review:'+digest({'case':case['id'],'snapshot':case['snapshot_hash']})
        old=self.repo.get('film',key)
        if old: return old
        controls=[r['case']['id'] for r in analogs['similar_nonfailures'][:8]]
        failures=[r['case']['id'] for r in analogs['similar_failures'][:8]]
        row={'id':key,'case_id':case['id'],'event_id':case['event']['id'],'created_at':now(),
             'status':'NEEDS_AUTHORIZED_FILM_OR_PLAY_LOG', 'failure_cases':failures,'control_cases':controls,
             'questions':[{'mechanism':k,'question':v} for k,v in MECHANISMS.items()],
             'instructions':'Review both failed and successful analogs. Link each claim to timecodes/play IDs; distinguish observable sequence from causal interpretation.',
             'pregame_feature_backfill':'PROHIBITED: create new later-available facts or candidate feature requests instead.'}
        return self.repo.append('film','queue',key,row,row['created_at'],row['event_id'])

    def annotate(self, value: dict) -> dict:
        if value.get('mechanism') not in MECHANISMS: raise FamilyError('Unknown film mechanism.')
        for field in ('event_id','source_id','reviewer','observation','locator'):
            if not value.get(field): raise FamilyError('Film note missing '+field)
        source=self.repo.get('public','source:'+identifier(value['source_id']))
        event=self.repo.get('public','event:'+identifier(value['event_id']))
        if source is None or event is None: raise FamilyError('Missing film source/event.')
        if moment(now())<=moment(event['starts_at']): raise FamilyError('Postgame film notes require a past event.')
        row=dict(value, recorded_at=now(), source_hash=source['local_sha256'],
                 kind='RETROSPECTIVE_OBSERVATION', causal_status='UNPROVEN',
                 pregame_eligible=False, human_review_claimed=value.get('reviewer_type')=='human_supplied')
        row['id']='note:'+digest(row)
        return self.repo.append('film','annotation',row['id'],row,row['recorded_at'],row['event_id'])

    def play_log(self, event_id: str, source_id: str, path: str | Path) -> dict:
        """Import normalized JSONL plays to outcome-only storage, with original-source mapping."""
        if not self.repo.get('public','source:'+identifier(source_id)): raise FamilyError('Source not captured.')
        event=self.repo.get('public','event:'+identifier(event_id))
        if event is None: raise FamilyError('Unknown event.')
        count=0
        with Path(path).open(encoding='utf-8') as f:
            for number,line in enumerate(f,1):
                if not line.strip(): continue
                p=json.loads(line)
                if p.get('event_id')!=event_id: raise FamilyError('Wrong play-log event.')
                row=dict(p,source_id=source_id,recorded_at=now(),locator=p.get('locator',f'line:{number}'))
                self.repo.append('outcomes','play','play:'+digest(row),row,row['recorded_at'],event_id)
                count+=1
        return {'event_id':event_id,'plays_written':count,'forecast_compartment':'NOT_TOUCHED'}

    def frames(self, authorized_video: str | Path, seconds: list[float], output: str | Path) -> list[str]:
        """Optional ffmpeg integration. No DRM bypass or external downloads."""
        source=Path(authorized_video).resolve(); destination=Path(output).resolve()
        if not source.is_file(): raise FamilyError('Provide a local video you are authorized to use.')
        destination.mkdir(parents=True,exist_ok=False); images=[]
        for index,second in enumerate(seconds):
            if second<0: raise FamilyError('Negative video timecode.')
            target=destination/f'frame_{index:05d}.jpg'
            process=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(second),'-i',str(source),
                                    '-frames:v','1','-n',str(target)],capture_output=True,text=True,timeout=60)
            if process.returncode: raise FamilyError('ffmpeg: '+process.stderr[-1000:])
            images.append(str(target))
        return images

    def external_review(self, command: list[str], request: dict) -> list[dict]:
        """An authorized installed model must return actual evidence-linked observations.

        We do not supply or simulate a visual model. Outputs remain unverified film notes.
        """
        if not command: raise FamilyError('No video-understanding backend configured.')
        result=subprocess.run(command,input=json.dumps(request),text=True,capture_output=True,
                              timeout=300,shell=False,check=False)
        if result.returncode: raise FamilyError('Media reviewer failed: '+result.stderr[-1000:])
        observations=json.loads(result.stdout)
        if not isinstance(observations,list): raise FamilyError('Media reviewer must return a list of observations.')
        return [self.annotate(dict(o,reviewer_type='external_model_unverified')) for o in observations]
