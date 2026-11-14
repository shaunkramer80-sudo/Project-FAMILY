"""Capture adapters: original bytes -> paired prices with explicit source claims.

No credentials or paywalls. Every excluded row is retained with its reason.
Fantasy payout equivalents and aggregator consensus never become real books.
"""
import html
import json
import re
import unicodedata
from datetime import timedelta
from html.parser import HTMLParser
from .domain import FamilyError, finite, moment
from .paired_market import implied_probability

# Deliberately conservative scope; unknown books stay in investigation.
BOOK_GROUPS = {
 'DraftKings':'DRAFTKINGS','Draft Kings':'DRAFTKINGS','FanDuel':'FANDUEL',
 'Fanatics':'FANATICS','BetMGM':'BETMGM','Caesars':'CAESARS',
 'Hard Rock':'HARD_ROCK','Hard Rock Bet':'HARD_ROCK',
 'BetRivers':'KAMBI_FEED_CLUSTER_UNVERIFIED','betPARX':'KAMBI_FEED_CLUSTER_UNVERIFIED',
 'Bally Bet':'KAMBI_FEED_CLUSTER_UNVERIFIED','theScore Bet':'THESCORE',
 'bet365':'BET365',
}
STAT_IDS = {'points':156,'rebounds_total':157,'assists':151,'three_pointers_made':162}

class Scripts(HTMLParser):
    def __init__(self):super().__init__();self.results=[];self.attrs=None;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=='script':self.attrs=dict(attrs);self.parts=[]
    def handle_data(self,data):
        if self.attrs is not None:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.attrs is not None:
            self.results.append((self.attrs,''.join(self.parts)));self.attrs=None

class Tables(HTMLParser):
    def __init__(self):super().__init__();self.tables=[];self.table=None;self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='table':self.table=[]
        elif tag=='tr' and self.table is not None:self.row=[]
        elif tag in ('th','td') and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('th','td') and self.cell is not None:self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:self.table.append(self.row);self.row=None
        elif tag=='table' and self.table is not None:self.tables.append(self.table);self.table=None


def json_scripts(raw):
    s=Scripts();s.feed(raw.decode('utf-8-sig'))
    for attrs,text in s.results:
        if attrs.get('type') in ('application/json','application/ld+json'):
            try:yield attrs,json.loads(text)
            except (ValueError,TypeError):continue


def bettingpros_bootstrap(raw):
    for attrs,value in json_scripts(raw):
        if 'island-props' in attrs.get('class','') and isinstance(value,dict) and 'offers'in value and 'events'in value:
            return value
    raise FamilyError('Captured BettingPros bootstrap unavailable; no assumed empty board.')


def name_key(name):
    return ''.join(c for c in unicodedata.normalize('NFKD',name).casefold() if c.isalnum() and not unicodedata.combining(c))


def publisher_time(text):
    # BettingPros bootstrap uses timezone-naive UTC field strings. This is an
    # explicit publisher-clock interpretation, never independent verification.
    if re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',text):return text.replace(' ','T')+'+00:00'
    moment(text);return text


def check_clock(quoted_at, captured_at, as_of):
    t=moment(quoted_at)
    if t>min(moment(captured_at),moment(as_of)):raise FamilyError('Future quote timestamp.')
    if moment(as_of)-t>timedelta(minutes=60):raise FamilyError('Stale quote timestamp.')


def player_packet(raw, candidate, capture, as_of):
    """Join event, exact player/stat and same-book/line sides, never page title."""
    v=bettingpros_bootstrap(raw);retained=[];sides={}
    if v.get('sport')!='NBA' or candidate['performance']['league']!='NBA':raise FamilyError('NBA adapter scope required.')
    events={str(e['id']):e for e in v['events'].get('events',[])}
    books={str(b['id']):b['name'] for b in v['books']}
    target=candidate['performance'];stat_id=STAT_IDS.get(candidate['stat'])
    if moment(as_of)>=moment(target['starts_at']):raise FamilyError('No live/postgame player-price import.')
    offers=v['offers']
    if not isinstance(offers,list):raise FamilyError('Explicit offer array required.')
    for offer in offers:
        try:
            e=events[str(offer['event_id'])]
            if e['home']!=candidate['home_abbreviation'] or e['visitor']!=candidate['away_abbreviation']:
                raise FamilyError('Different matchup retained; names alone cannot join.')
            if moment(publisher_time(e['scheduled']))!=moment(target['starts_at']):raise FamilyError('Different scheduled event time/date.')
            if offer['market_id']!=stat_id:raise FamilyError('Different stat; do not price another market with this forecast.')
            players=offer.get('participants',[])
            if len(players)!=1 or name_key(players[0]['name'])!=name_key(candidate['player']):raise FamilyError('Player identity mismatch.')
            if str(offer['player_id'])!=str(players[0]['id']):raise FamilyError('Provider participant IDs disagree.')
            if offer.get('active') is not True:raise FamilyError('Inactive offer retained.')
        except (FamilyError,KeyError,TypeError,ValueError) as exc:
            retained.append(dict(offer=offer,reason=str(exc),candidate_retained=True));continue
        for selection in offer.get('selections',[]):
            side=selection.get('selection')
            for book in selection.get('books',[]):
                name=books.get(str(book.get('id')),'UNKNOWN_BOOK')
                for row in book.get('lines',[]):
                    item=dict(offer_id=offer.get('id'),book=name,side=side,original_line=row,candidate_retained=True)
                    try:
                        if name not in BOOK_GROUPS:
                            raise FamilyError('Nonstandard payout, consensus, or unknown book contract; retain without treating cost as sportsbook odds.')
                        if side not in ('over','under') or selection.get('active') is not True or row.get('active') is not True or row.get('is_off') is not False or row.get('main') is not True:
                            raise FamilyError('Inactive, off, alternate or ambiguous side.')
                        line=finite(row['line'],'line');price=row['cost'];implied_probability(price)
                        clock=publisher_time(row['updated']);check_clock(clock,capture['captured_at'],as_of)
                        key=(name,line);entry=sides.setdefault(key,{})
                        # Do not weight repeated snapshots or silently select an old side.
                        if side not in entry or moment(clock)>moment(entry[side]['quoted_at']):
                            entry[side]=dict(price=price,quoted_at=clock,evidence=item)
                    except (FamilyError,KeyError,TypeError,ValueError) as exc:
                        retained.append(dict(item,reason=str(exc)))
    quotes=[]
    for (book,line),pair in sides.items():
        if set(pair)!= {'over','under'}:
            retained.append(dict(book=book,line=line,sides=pair,reason='Only one side observed; no invented counterpart.',candidate_retained=True));continue
        if abs(moment(pair['over']['quoted_at'])-moment(pair['under']['quoted_at']))>timedelta(minutes=5):
            retained.append(dict(book=book,line=line,sides=pair,reason='Sides captured at materially different publisher times.',candidate_retained=True));continue
        quotes.append(dict(book=book,operator_group=BOOK_GROUPS[book],line=line,price_for=pair['over']['price'],price_against=pair['under']['price'],
            quoted_at=min(pair['over']['quoted_at'],pair['under']['quoted_at']),source_url=capture['url'],main_line=True,timestamp_basis='PUBLISHER_TIMESTAMP_CLAIM'))
    scope=target['performance_scope']
    packet=dict(schema='family.market.consensus.v1',event_id=target['event_id'],league='NBA',starts_at=target['starts_at'],
        contract=dict(family='player_prop',participant=target['forecast']['participant'],stat=target['forecast']['stat'],period=scope['period'],overtime=scope['overtime'],settlement='UNKNOWN_NOT_VERIFIED'),quotes=quotes)
    return dict(packet=packet,retained=retained,input_offers=len(offers),paired_book_lines=len(quotes),
                player_identity='EXACT_NORMALIZED_NAME_PLUS_PROVIDER_ID_CLAIM_NOT_INDEPENDENT_VERIFICATION',
                publisher_naive_clock_interpretation='UTC_ASSUMPTION',settlement_verified=False)


def agent_total_packet(raw, game, capture, as_of):
    """Full board rows keep each book's own total line and both prices."""
    scripts=[v for _,v in json_scripts(raw) if isinstance(v,dict)]
    event=next((v for v in scripts if v.get('@type')=='SportsEvent'),None)
    dataset=next((v for v in scripts if v.get('@type')=='Dataset'),None)
    if not event or not dataset:raise FamilyError('Structured source event and update clock required.')
    def label(team):return team.get('displayName') or team.get('name')
    if event.get('sport')!=game['league'] or event['homeTeam']['name']!=label(game['home']) or event['awayTeam']['name']!=label(game['away']):
        raise FamilyError('Wrong teams or league in captured odds board.')
    delta=(moment(event['startDate'])-moment(game['starts_at'])).total_seconds()
    if abs(delta)>900:raise FamilyError('Event date/start conflict exceeds explicit 15-minute research tolerance.')
    if moment(as_of)>=min(moment(game['starts_at']),moment(event['startDate'])):raise FamilyError('No live/postgame quote import.')
    clock=dataset['dateModified'];check_clock(clock,capture['captured_at'],as_of)
    parser=Tables();parser.feed(raw.decode('utf-8-sig'))
    tables=[t for t in parser.tables if t and t[0]==['Sportsbook',label(game['away']),label(game['home']),'Spread ('+label(game['home'])+')','Total','O / U']]
    if len(tables)!=1:raise FamilyError('Exactly one full event odds board required.')
    quotes=[];retained=[]
    for cells in tables[0][1:]:
        try:
            if len(cells)!=6:raise FamilyError('Malformed full-board row.')
            book=cells[0]
            if book not in BOOK_GROUPS:raise FamilyError('Book outside configured conventional-price scope; retained.')
            line=float(cells[4]);prices=cells[5].split('/')
            if len(prices)!=2:raise FamilyError('Both same-book sides required.')
            over,under=map(lambda x:int(x.strip().replace('−','-')),prices)
            implied_probability(over);implied_probability(under)
            quotes.append(dict(book=book,operator_group=BOOK_GROUPS[book],line=line,price_for=over,price_against=under,quoted_at=clock,source_url=capture['url'],main_line=True,timestamp_basis='PUBLISHER_TIMESTAMP_CLAIM'))
        except (FamilyError,ValueError,TypeError) as exc:retained.append(dict(cells=cells,reason=str(exc),candidate_retained=True))
    # Existing consensus contract uses generic game/points for totals; units
    # remain explicit in this wrapper so NHL goal totals cannot become props.
    packet=dict(schema='family.market.consensus.v1',event_id=game['event_id'],league=game['league'],starts_at=game['starts_at'],
        contract=dict(family='total',participant='game',stat='points',period='full_game',overtime='UNKNOWN',settlement='UNKNOWN_NOT_VERIFIED'),quotes=quotes)
    return dict(packet=packet,retained=retained,input_rows=len(tables[0])-1,paired_book_lines=len(quotes),
        units='goals' if game['league']=='NHL' else 'points',source_starts_at=event['startDate'],anchor_starts_at=game['starts_at'],
        source_start_difference_seconds=delta,event_link='EXACT_TEAM_NAMES_AND_LOCAL_DATE_WITH_DECLARED_15_MINUTE_TOLERANCE_ASSUMPTION',
        settlement_verified=False,operator_independence_verified=False,shared_feed_cluster_is_conservative_assumption=True)
