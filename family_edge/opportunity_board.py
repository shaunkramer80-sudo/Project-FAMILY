"""Join an entire slate's context without inventing prices or playing time."""
from .domain import FamilyError, finite, moment
from .player_context import name_key


def validate_quote(q):
    required=('event_namespace','event_id','person_namespace','person_id','player_name','stat',
              'side','period','overtime','jurisdiction','source_id','source_locator','captured_at','price_time_basis')
    if any(not isinstance(q.get(k),str) or not q[k].strip() for k in required):
        raise FamilyError('A prop quote requires exact event/player/market/source labels.')
    if q.get('book')!='Hard Rock' or q['side'] not in ('over','under'):
        raise FamilyError('Exact Hard Rock over/under selection required.')
    if finite(q.get('line'),'prop threshold')<0:raise FamilyError('Negative count threshold unsupported.')
    odds=finite(q.get('american_odds'),'American odds')
    if abs(odds)<100 or odds!=int(odds):raise FamilyError('Invalid American odds.')
    moment(q['captured_at'])
    if q['price_time_basis'] not in ('EXPLICIT_QUOTE_TIMESTAMP_CLAIM','RETRIEVAL_TIME_ONLY'):
        raise FamilyError('Quote update-time basis must be explicit.')
    if q['price_time_basis']=='EXPLICIT_QUOTE_TIMESTAMP_CLAIM':
        if moment(q['price_as_of'])>moment(q['captured_at']):raise FamilyError('Quote update cannot follow capture.')
    return q


def build_board(games,rosters,contexts,links,*,as_of,quotes=()):
    for q in quotes:validate_quote(q)
    board=[];unmatched=[];used_quotes=set();seen_claims=set()
    for game in games:
        context=contexts.get(game['event_id'])
        if context and context['event_id']!=game['event_id']:raise FamilyError('Context event identity mismatch.')
        claims=context.get('reported_claims',[]) if context else []
        if any(c['team_id'] not in (game['home']['id'],game['away']['id']) for c in claims):
            raise FamilyError('Context team is outside this matchup.')
        for side in ('home','away'):
            team=game[side];key=game['league']+':'+team['id'];roster=rosters.get(key,{})
            for player in roster.get('reported_players',[]):
                identity=(game['event_id'],team['id'],player['person_id'])
                matches=[c for c in claims if c['team_id']==team['id'] and c['person_id']==player['person_id']]
                seen_claims.update((game['event_id'],c['team_id'],c['person_id']) for c in matches)
                disputed_names=any(name_key(c['name'])!=name_key(player['name']) for c in matches)
                disputed_status=len({c['status'] for c in matches})>1
                future_status=any(c.get('freshness_status')=='FUTURE_UPDATE_DISPUTED' for c in matches)
                link=links.get((team['id'],player['person_id'])) if game['league']=='NBA' else None
                price_matches=[]
                for i,q in enumerate(quotes):
                    if q['event_namespace']=='ESPN' and q['event_id']==game['event_id'] and q['person_namespace']=='ESPN' and q['person_id']==player['person_id']:
                        used_quotes.add(i)
                        flags=[]
                        if name_key(q['player_name'])!=name_key(player['name']):flags.append('PLAYER_NAME_DISAGREEMENT')
                        if moment(q['captured_at'])>moment(as_of):flags.append('QUOTE_NOT_YET_CAPTURED')
                        if q.get('displayed_starts_at') and moment(q['displayed_starts_at'])!=moment(game['starts_at']):flags.append('BOOK_SCHEDULE_TIME_DISAGREEMENT')
                        if q['price_time_basis']=='RETRIEVAL_TIME_ONLY':flags.append('PRICE_UPDATE_TIME_UNKNOWN')
                        if q['price_time_basis']=='EXPLICIT_QUOTE_TIMESTAMP_CLAIM' and (moment(as_of)-moment(q['price_as_of'])).total_seconds()>3600:flags.append('QUOTE_OLDER_THAN_60_MINUTES')
                        flags+=['FLORIDA_EXECUTION_NOT_VERIFIED','EXACT_SETTLEMENT_NOT_INDEPENDENTLY_VERIFIED']
                        price_matches.append(dict(quote=q,cross_reference_flags=flags,model_probability=None,certified_edge=False))
                board.append(dict(event_namespace='ESPN',event_id=game['event_id'],league=game['league'],season=game['season'],
                                  starts_at=game['starts_at'],team_id=team['id'],team=team['displayName'],
                                  person_namespace='ESPN',person_id=player['person_id'],player=player['name'],
                                  roster_source_id=roster.get('source_id'),roster_status_claim=player.get('reported_status'),
                                  event_availability_claims=matches,
                                  availability_state='DISPUTED_PLAYER_NAME' if disputed_names else 'SOURCE_STATUS_DISAGREEMENT' if disputed_status else 'FUTURE_UPDATE_DISPUTED' if future_status else 'EVENT_SOURCE_REPORT_PRESENT' if matches else 'NO_EVENT_REPORT_NOT_CLEARANCE',
                                  context_source_id=context.get('source_id') if context else None,
                                  identity_link=link,history_context=link.get('historical_minutes') if link else None,
                                  confirmed_appearance=False,expected_minutes_or_ice_time=None,
                                  prop_quotes=price_matches,prop_price_state='SOURCE_LINKED_QUOTES_REQUIRE_REVIEW' if price_matches else 'EXACT_CURRENT_HARD_ROCK_PROP_NOT_CAPTURED',
                                  candidate_retained=True,automatic_pass_or_discard=False,future_probability=None,grade=None,
                                  investigation_tasks=['Verify game-specific opportunity before forecasting; historical minutes are descriptive.',
                                                       'Resolve identity/status/market disagreements explicitly; preserve every source claim.']))
        for c in claims:
            if (game['event_id'],c['team_id'],c['person_id']) not in seen_claims:
                unmatched.append(dict(claim=c,reason='EVENT_REPORT_WITHOUT_MATCHING_CAPTURED_TEAM_ROSTER_ENTRY',candidate_retained=True))
    unbound=[dict(quote=q,reason='EVENT_OR_PERSON_NAMESPACE_NOT_MATCHED_TO_CAPTURED_SLATE',candidate_retained=True) for i,q in enumerate(quotes) if i not in used_quotes]
    return dict(as_of=as_of,players=board,unmatched_event_reports=unmatched,unmatched_quotes=unbound,
                research_only=True,fortress='HOLD',vault='NO_PROMOTION',forecasts_modified=False)
