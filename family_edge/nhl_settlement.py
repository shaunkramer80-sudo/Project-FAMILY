"""Published rule evidence with book/jurisdiction scope and preserved custody.

Observing a rule document does not verify an aggregator's exact market label,
state, operator identity, or execution. No inferred shootout rate is installed.
"""
import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit
from .domain import FamilyError, digest, moment

class VisibleText(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script'):self.hidden+=1
    def handle_endtag(self,tag):
        if tag in ('style','script'):self.hidden=max(0,self.hidden-1)
    def handle_data(self,text):
        if not self.hidden:self.parts.append(text)

def text_content(raw):
    parser=VisibleText();parser.feed(raw.decode('utf-8-sig'))
    return ' '.join(' '.join(parser.parts).split())

def rule_evidence(raw, capture, *, book, jurisdiction, source_id,
                  landing_raw=None, landing_capture=None, landing_source_id=None):
    if hashlib.sha256(raw).hexdigest()!=capture['sha256']:raise FamilyError('Rule original digest mismatch.')
    host=urlsplit(capture['url']).hostname
    text=text_content(raw);clauses=[];parent=None
    if book=='Hard Rock Bet' and jurisdiction=='FL':
        if host!='docs.google.com' or landing_raw is None or landing_capture is None:
            raise FamilyError('Hard Rock published document requires official landing-page custody.')
        if urlsplit(landing_capture['url']).hostname!='www.hardrock.bet' or urlsplit(landing_capture['url']).path!='/fl/house-rules/':
            raise FamilyError('Florida rule scope requires official Florida landing page.')
        if hashlib.sha256(landing_raw).hexdigest()!=landing_capture['sha256']:raise FamilyError('Rule landing digest mismatch.')
        ids=re.findall(r'data-doc-id=[\"\x27]([^\"\x27]+)',landing_raw.decode('utf-8-sig'))
        if len(ids)!=1 or not urlsplit(capture['url']).path.startswith('/document/d/'+ids[0]+'/'):
            raise FamilyError('Rule document is not the one linked by the official page.')
        start=text.find('In the event of a game being decided by a penalty shootout, then one goal will be added')
        if start<0:raise FamilyError('Expected explicit shootout-award clause absent; retain for investigation.')
        section=text[max(0,start-800):start+3500]
        if 'Pregame and live bets include overtime and penalty shootouts unless specifically stated otherwise.' not in section:
            raise FamilyError('Explicit default overtime/exception scope unavailable.')
        if 'Player Proposition bets' not in section or 'will not consider shootout goals as individual player goals' not in section:
            raise FamilyError('Player-prop exception unavailable; do not generalize a game rule to individuals.')
        clauses=['GAME_TOTAL_COUNTS_ONE_SHOOTOUT_AWARD','DEFAULT_INCLUDES_OVERTIME_UNLESS_STATED_OTHERWISE',
                 'INDIVIDUAL_SHOOTOUT_ATTEMPTS_NOT_PLAYER_GOALS','PERIOD_MARKETS_HAVE_SEPARATE_RULES']
        parent=dict(source_id=landing_source_id,sha256=landing_capture['sha256'],url=landing_capture['url'],captured_at=landing_capture['captured_at'])
    elif book=='FanDuel' and jurisdiction=='CT':
        if host!='d38ayms4az88sz.cloudfront.net' or '/SB/CT/' not in urlsplit(capture['url']).path:
            raise FamilyError('Expected scoped FanDuel Connecticut publication.')
        start=text.find('US Ice Hockey (General)')
        if start<0:raise FamilyError('US hockey rules section missing.')
        section=text[start:start+6500]
        required=['In the event of a shootout, the winning team will be credited with one goal.',
                  'Shootout goals do not apply to player props unless explicitly stated in market name.',
                  'Money Line/Puck Line/Total Goals/Alternates - Includes overtime and any subsequent shootout for settlement purposes.']
        if not all(s in section for s in required):raise FamilyError('Scoped full-game and player-prop clauses incomplete.')
        clauses=['GAME_TOTAL_COUNTS_ONE_SHOOTOUT_AWARD','FULL_GAME_INCLUDES_OVERTIME_UNLESS_STATED_OTHERWISE',
                 'PLAYER_PROPS_EXCLUDE_SHOOTOUT_UNLESS_LABEL_STATES_OTHERWISE','FLAT_TOTAL_CAN_PUSH']
    else:raise FamilyError('Unimplemented published-rule source or jurisdiction; retain unknown.')
    return dict(schema='family.nhl.published-rule-evidence.v1',book=book,jurisdiction=jurisdiction,league='NHL',
                market_family='game_total',period='full_game',clauses=clauses,shootout_award_goals=1,
                source_id=source_id,source_sha256=capture['sha256'],source_url=capture['url'],source_captured_at=capture['captured_at'],
                official_landing=parent,rule_text_observed=True,execution_contract_verified=False,
                exceptions_must_be_checked=True,scope='Published default full-game rule only; verify actual quote jurisdiction, label and exceptions.')

def verify_rule_evidence(evidence, source_loader, when):
    """Re-extract the interpretation from hash-bound captured originals."""
    if evidence.get('schema')!='family.nhl.published-rule-evidence.v1':raise FamilyError('Unsupported rule evidence schema.')
    raw,source=source_loader(evidence['source_id'],when,decode_json=False)
    if source['local_sha256']!=evidence['source_sha256']:raise FamilyError('Rule evidence original identity changed.')
    capture=dict(url=source['source_url'],sha256=source['local_sha256'],captured_at=source['captured_at'])
    kw={}
    if evidence['official_landing']:
        parent=evidence['official_landing'];body,meta=source_loader(parent['source_id'],when,decode_json=False)
        if meta['local_sha256']!=parent['sha256']:raise FamilyError('Rule landing original identity changed.')
        kw=dict(landing_raw=body,landing_capture=dict(url=meta['source_url'],sha256=meta['local_sha256'],captured_at=meta['captured_at']),landing_source_id=parent['source_id'])
    checked=rule_evidence(raw,capture,book=evidence['book'],jurisdiction=evidence['jurisdiction'],source_id=evidence['source_id'],**kw)
    if digest(checked)!=digest(evidence):raise FamilyError('Rule interpretation changed from original captured evidence.')
    if moment(evidence['source_captured_at'])>moment(when):raise FamilyError('Future rule source.')
    return checked
