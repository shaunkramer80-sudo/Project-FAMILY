"""Whole-slate cross references; namespace, time and book disagreements stay visible."""
from datetime import datetime
from html.parser import HTMLParser
import json
from zoneinfo import ZoneInfo
from .domain import FamilyError, moment, stamp


def parse_scoreboard(raw, league, day):
    if league not in ('NBA','NHL'): raise FamilyError('Unsupported daily league.')
    j=json.loads(raw)
    if not isinstance(j.get('events'),list):raise FamilyError('Missing events is not proof of an empty slate.')
    games=[];seen=set()
    for e in j['events']:
        if moment(e['date']).astimezone(ZoneInfo('America/New_York')).date().isoformat()!=day:continue
        if e['id'] in seen:raise FamilyError('Duplicate provider event identity.')
        seen.add(e['id'])
        comps=e['competitions']
        if len(comps)!=1:raise FamilyError('Ambiguous event competition.')
        c=comps[0];sides={x['homeAway']:x['team'] for x in c['competitors']}
        if len(c['competitors'])!=2 or set(sides)!= {'home','away'}:raise FamilyError('Invalid matchup sides.')
        games.append(dict(league=league,event_namespace='ESPN',event_id=e['id'],starts_at=stamp(e['date']),
                          home=sides['home'],away=sides['away'],season=e['season'],
                          source_status=e.get('status',{}).get('type',{}),
                          non_Hard_Rock_odds_excluded=len(c.get('odds',[])),
                          player_appearance_confirmed=False,model_probability=None))
    return games


class Node:
    def __init__(self,tag='',attrs=()):self.tag=tag;self.attrs=dict(attrs);self.children=[];self.data=[]
    def has(self,cls):return cls in self.attrs.get('class','').split()
    def descendants(self):
        for c in self.children:
            yield c;yield from c.descendants()
    def text(self):return ' '.join(self.data+[c.text() for c in self.children]).strip()


class Tree(HTMLParser):
    def __init__(self):super().__init__();self.root=Node();self.stack=[self.root]
    def handle_starttag(self,tag,attrs):
        n=Node(tag,attrs);self.stack[-1].children.append(n)
        if tag not in ('img','meta','link','br','input','hr','source','wbr','area','base','embed','param','track','col'):self.stack.append(n)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:self.stack=self.stack[:i];break
    def handle_data(self,data):
        if data.strip():self.stack[-1].data.append(data.strip())


def parse_winner_widget(raw, day):
    p=Tree();p.feed(raw.decode('utf-8'))
    cards=[n for n in p.root.descendants() if n.has('upcoming-game-card')]
    if not cards:raise FamilyError('No recognized cards; do not infer absent markets.')
    games=[]
    for card in cards:
        times=[n for n in card.descendants() if n.has('match_time')]
        if not times and not any(n.attrs.get('data-odds') for n in card.descendants()) and card.text() in ('','vs'):
            continue  # Empty loading templates, not market records.
        if len(times)!=1:raise FamilyError('Missing or ambiguous widget date.')
        t=times[0].attrs
        local=datetime.strptime(t['data-datetime'],'%Y-%m-%d %I:%M %p').replace(tzinfo=ZoneInfo(t['data-timezone']))
        if not times[0].text().endswith('ET'):raise FamilyError('Widget visible clock timezone not explicit.')
        visible=local.replace(tzinfo=ZoneInfo('America/New_York'))
        if visible.date().isoformat()!=day:continue
        teams=[]
        for row in (n for n in card.descendants() if n.has('tb-tr-td')):
            labels=[n.text() for n in row.descendants() if n.has('player-position-label')]
            quotes=[n.attrs for n in row.descendants() if n.attrs.get('data-event-name')=='Winner']
            if len(labels)!=1 or len(quotes)!=1:raise FamilyError('Ambiguous team/winner row.')
            q=quotes[0];odds=int(q['data-odds'])
            if abs(odds)<100:raise FamilyError('Invalid American quote.')
            teams.append(dict(name=labels[0],american_odds=odds,book_event_id=q['data-event-id'],
                              book_market_id=q['data-market-id'],book_outcome_id=q['data-outcome-id']))
        if len(teams)!=2 or teams[0]['book_event_id']!=teams[1]['book_event_id'] or teams[0]['book_market_id']!=teams[1]['book_market_id'] or teams[0]['book_outcome_id']==teams[1]['book_outcome_id']:
            raise FamilyError('Winner pair identities disagree.')
        games.append(dict(book='Hard Rock',teams=teams,displayed_starts_at=stamp(visible.isoformat()),
                          structured_starts_at=stamp(local.isoformat()),visible_time_label=times[0].text(),
                          source_time_attributes=t,timezone_metadata_disagrees=visible.utcoffset()!=local.utcoffset(),
                          price_time_basis='RETRIEVAL_TIME_ONLY',jurisdiction_verified=False,settlement_verified=False))
    return games


def match_widget(game, quotes):
    names={game['home']['displayName'],game['away']['displayName']}
    matches=[q for q in quotes if {t['name'] for t in q['teams']}==names]
    if len(matches)!=1:return dict(status='MISSING_OR_AMBIGUOUS_BOOK_MATCH',quotes=[],candidate_retained=True)
    q=matches[0]
    delta=(moment(q['displayed_starts_at'])-moment(game['starts_at'])).total_seconds()/60
    return dict(status='SOURCE_NAMES_MATCH_TIME_DISPUTED' if delta else 'SOURCE_NAMES_AND_TIME_AGREE',
                book_event_namespace='HARD_ROCK_EMBEDDED_PROVIDER',quotes=q['teams'],
                displayed_starts_at=q['displayed_starts_at'],schedule_difference_minutes=delta,
                structured_starts_at=q['structured_starts_at'],timezone_metadata_disagrees=q['timezone_metadata_disagrees'],
                price_time_basis=q['price_time_basis'],jurisdiction_verified=False,settlement_verified=False,
                certified_edge=False,candidate_retained=True)


def roster_claims(raw, expected_team_id):
    j=json.loads(raw)
    if str(j.get('team',{}).get('id'))!=str(expected_team_id):raise FamilyError('Roster team identity mismatch.')
    athletes=j.get('athletes')
    if not isinstance(athletes,list):raise FamilyError('Roster schema unknown.')
    flat=[]
    for item in athletes:
        if 'items' in item:flat.extend(item['items'])
        else:flat.append(item)
    ids=[a['id'] for a in flat]
    if len(ids)!=len(set(ids)):raise FamilyError('Duplicate roster player identity.')
    return dict(team_id=str(expected_team_id),provider_timestamp=j.get('timestamp'),source_season=j.get('season'),
                reported_players=[dict(person_namespace='ESPN',person_id=a['id'],name=a['displayName'],
                                       reported_status=a.get('status'),reported_injuries=a.get('injuries',[]),
                                       confirmed_game_appearance=False,expected_minutes_or_ice_time=None) for a in flat],
                roster_listing_is_not_a_confirmed_lineup=True)
