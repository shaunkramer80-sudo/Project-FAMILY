"""Provisional market summaries, never exact ticket prices or model validation."""
import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import timedelta
from .domain import FamilyError, finite, moment, digest, identifier


def implied(odds):
    value=finite(odds,'American odds')
    if value!=int(value) or abs(value)<100:raise FamilyError('Valid integer American odds required.')
    return 100/(value+100) if value>0 else -value/(-value+100)


def summarize(packet,as_of):
    required={'schema','event_id','league','participant','stat','period','quotes'}
    if (not isinstance(packet,dict) or set(packet)!=required or packet['schema']!='family.market-consensus.v1' or
            packet['league'] not in ('NFL','NBA','NHL','MLB','WNBA') or packet['period']!='full_game' or
            any(not isinstance(packet[k],str) or not packet[k].strip() for k in ('event_id','participant','stat')) or
            not isinstance(packet['quotes'],list) or not 1<=len(packet['quotes'])<=30):
        raise FamilyError('Explicit bounded same-event/player/stat/full-game market packet required.')
    t=moment(as_of);books=set();groups=defaultdict(list);prices=[];warnings=[]
    qkeys={'book','line','over_odds','under_odds','observed_at','quoted_at','url'}
    for q in packet['quotes']:
        if not isinstance(q,dict) or set(q)!=qkeys:raise FamilyError('Exact quote fields required.')
        book=q['book']
        if not isinstance(book,str) or not book.strip() or book.strip().casefold() in books:
            raise FamilyError('One latest snapshot per unique named book; duplicate rows would overweight a book.')
        books.add(book.strip().casefold())
        line=finite(q['line'],'line')
        if line<0 or line*2!=int(line*2):raise FamilyError('Nonnegative integer or half-integer source lines required.')
        if not isinstance(q['url'],str) or not re.match(r'^https?://[^/\s]+',q['url']):raise FamilyError('Quote source URL required.')
        if not isinstance(q['observed_at'],str) or (q['quoted_at'] is not None and not isinstance(q['quoted_at'],str)):
            raise FamilyError('Explicit observation timestamp and optional quote timestamp required.')
        observed=moment(q['observed_at'])
        if observed>t or t-observed>timedelta(minutes=60):raise FamilyError('Refresh page observation; no future/stale capture.')
        if q['quoted_at'] is None:
            warnings.append(book+': book update time unknown')
        else:
            quoted=moment(q['quoted_at'])
            if quoted>observed:raise FamilyError('Quote update claim follows observation.')
            if t-quoted>timedelta(hours=6):warnings.append(book+': published snapshot older than six hours')
        over,under=implied(q['over_odds']),implied(q['under_odds'])
        pair=over+under
        if not .8<=pair<=1.5:raise FamilyError('Implausible paired odds; check market identity and extraction.')
        groups[line].append(dict(book=book,over=over,under=under,no_vig_over=over/pair))
        prices.append(line)
    mean=sum(prices)/len(prices)
    group_rows=[]
    for line,rows in sorted(groups.items()):
        group_rows.append(dict(line=line,books=len(rows),mean_over_break_even=sum(q['over'] for q in rows)/len(rows),
            mean_under_break_even=sum(q['under'] for q in rows)/len(rows),
            mean_no_vig_over=sum(q['no_vig_over'] for q in rows)/len(rows)))
    return dict(schema='family.market-consensus.summary.v1',event_id=packet['event_id'],league=packet['league'],
        participant=packet['participant'],stat=packet['stat'],period=packet['period'],as_of=as_of,
        books=len(books),mean_line=mean,line_range=[min(prices),max(prices)],
        model_reference_line=math.floor(mean*2+.5)/2,
        reference_line_rule='Mean rounded to nearest0.5; ties upward. Reference may not be offered.',
        price_groups=group_rows,pooled_price_probability=None if len(groups)>1 else group_rows[0]['mean_no_vig_over'],
        status='PROVISIONAL_CONSENSUS' if len(books)>1 else 'SINGLE_BOOK_PROXY',warnings=warnings,
        packet_hash=digest(packet),account_quote_verified=False,boost_eligibility_verified=False,
        model_probability=None,calibrated_edge=None,joint_probability=None,release=False,
        ticket_check='Check actual offered line, odds, rules and token before submitting a ticket; research continues now.')


def from_source(repo,source_id,as_of):
    source=repo.get('public','source:'+identifier(source_id)) or repo.get('genesis','source:'+source_id)
    if not source or source.get('protected') is not False:raise FamilyError('Explicit unprotected captured source required.')
    sha=source.get('local_sha256')
    if not isinstance(sha,str) or not re.fullmatch('[0-9a-f]{64}',sha):raise FamilyError('Invalid source address.')
    if any(not isinstance(source.get(k),str) for k in ('public_available_at','captured_at')):
        raise FamilyError('Explicit source timestamps required.')
    if not moment(source['public_available_at'])<=moment(source['captured_at'])<=moment(as_of):
        raise FamilyError('Source chronology invalid.')
    if moment(as_of)-moment(source['captured_at'])>timedelta(minutes=60):raise FamilyError('Source capture stale.')
    path=repo.root/'raw'/sha
    if path.is_symlink() or not path.is_file() or path.stat().st_size>1_000_000:raise FamilyError('Source original unavailable or redirected.')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:raise FamilyError('Source original changed.')
    result=summarize(json.loads(raw),as_of)
    result.update(source_id=source_id,source_sha256=sha,source_record_hash=digest(source),
                  source_authentication='NOT_ESTABLISHED')
    return result
