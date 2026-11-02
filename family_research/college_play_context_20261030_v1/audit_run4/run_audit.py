from hypotheses import evaluate

def audit(pack,digest):
    assert len(pack['player_boxscores'])==1706
    later=pack['_later_input']
    result=evaluate(pack['player_boxscores'],later['player_boxscores'])
    result['source_sha256']=digest
    result['schedule_receipts']=later['receipts']
    result['eligible_completed_games']=later['events']
    result['excluded_schedule_games']=list({r['game_id']:r for r in later['excluded']}.values())
    result['collection_failures']=later['failures']
    result['prediction_status']='Computed November2 from frozen pre-October30 history; not a reconstructed original forecast.'
    result['final_status']='NO_ELIGIBLE_POST_FREEZE_OUTCOMES' if not later['events'] else 'LIMITED_RETROSPECTIVE_CHECK'
    result['limits']=['Eight target team schedules checked; no extension to a cherry-picked replacement cohort.',
       'Passing the eight synthetic tests proves implementation checks, not predictive skill.',
       'Routes, snap shares and original publication timestamps remain missing.',
       'Both failed worker retry branches remain closed; no new model request this run.']
    return result,{}
