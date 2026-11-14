"""Deterministic FL03 renderer: exact registered portrait skin, factual text from records.

Reference pixels are artwork only. All example sports content is masked before
structured text is drawn. Long content fails layout checks instead of shrinking.
"""
import hashlib
import html
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .coa_contract import validate_board

REGIONS={'header_meta':(628,13,846,100),'header_mode':(323,78,551,100),'header_banner':(284,103,563,117),'diamond':(25,128,840,273),
 'summary':(24,295,840,347),'gold':(21,372,458,727),
 'platinum':(470,372,846,543),'guide':(471,553,846,723),
 'props':(20,737,846,1174),'parlays':(22,1185,843,1430),'footer':(23,1450,842,1527)}

def render(board, manifest, root, reference, registry, output, *, allow_test=False):
    ref=Path(reference); raw=ref.read_bytes(); spec=json.loads(Path(registry).read_text())
    if hashlib.sha256(raw).hexdigest()!=spec['sha256']: raise ValueError('Unregistered visual reference')
    im=Image.open(ref).convert('RGB')
    if im.size!=(864,1536) or spec['dimensions']!=[864,1536]: raise ValueError('Reference proportions changed')
    audit=validate_board(board,manifest,root,allow_test=allow_test)
    if audit['errors']: raise ValueError('Invalid board: '+ '; '.join(audit['errors']))
    scale=2; im=im.resize((1728,3072),Image.Resampling.LANCZOS); draw=ImageDraw.Draw(im)
    font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    boxes=[]
    def rect(b,color='#030f19',edge='#a68532'):
        draw.rectangle(tuple(round(x*scale) for x in b),fill=color,outline=edge,width=2)
    def text(b,value,size=11,color='#e9edf0'):
        f=ImageFont.truetype(font,size*scale); lines=str(value).split('\n'); line_h=(size+2)*scale
        width=max((draw.textlength(x,font=f) for x in lines),default=0)
        if width>(b[2]-b[0]-8)*scale or len(lines)*line_h>(b[3]-b[1])*scale: raise ValueError('Text overflow: '+str(value))
        for i,line in enumerate(lines): draw.text((b[0]*scale+4*scale,b[1]*scale+i*line_h),line,font=f,fill=color)
        boxes.append({'box':list(b),'text':str(value),'font_px':size*scale})
    for key,b in REGIONS.items(): rect(b,edge='#258dc0' if key=='diamond' else '#a68532')
    text((632,14,842,33),board['requested_date'],12,'#78d4ff')
    text((632,37,842,56),' / '.join(sorted({r['sport'] for r in board['rows']})) or 'EVIDENCE GAP',11)
    text((632,59,842,78),'HINDSIGHT' if board['content_mode']=='PERFECT_HINDSIGHT' else 'LIVE / PREGAME',11)
    text((632,81,842,99),'001 | PARTIAL' if not audit['complete_perfect'] else '001 | CHECKED',11)
    text((327,81,548,100),'HINDSIGHT | PARTIAL' if not audit['complete_perfect'] else 'CHECKED HINDSIGHT',11,'#f4d45f')
    text((288,104,560,117),'EVIDENCE GAP | NO WINNING CLAIMS' if not board['rows'] else 'STRUCTURED RECORDS | CHECKED',8)
    def rows(section): return [r for r in board['rows'] if r['section']==section]
    def label(r): return board['entities'][r['entity_id']]['name']
    im.paste(Image.open(ref).convert('RGB').crop((28,130,92,182)).resize((128,104),Image.Resampling.LANCZOS),(56,260))
    text((100,130,837,156),'DIAMOND OF THE DAY',19,'#78d4ff')
    ds=rows('DIAMOND')
    if ds:
        r=ds[0];text((29,161,836,190),label(r)+' | '+r['market']+' | '+r['side'],14)
        text((29,192,836,217),'Actual: '+str(r['actual_result'])+' | '+r['settlement_status'],13)
        text((29,220,836,247),'Decimal price: '+str(r['historical_price']),13)
        text((29,249,836,270),'Highest-priced verified winner among reviewed markets',12)
    else: text((100,166,836,240),'UNFILLED — verified underdog and pre-event price missing\nNo illustrated selection adopted as evidence',14,'#f3c66a')
    for i,(name,cap) in enumerate([('GOLD',12),('PLATINUM',3),('PROPS',20),('PARLAYS',3)]):
        count=len(rows(name)) if name!='PARLAYS' else sum(len(p['legs'])==n for p,n in zip(board['parlays'],(5,6,7)))
        text((28+i*204,301,228+i*204,342),name+'\n'+str(count)+' / '+str(cap)+' supported',12,'#f0d477')
    text((28,378,446,403),'GOLD VAULT — 12 SLOTS',16,'#f3d269')
    for i in range(12):
        b=(28,408+i*25,446,432+i*25);r=rows('GOLD')[i] if i<len(rows('GOLD')) else None
        text(b,str(i+1)+'. '+(label(r)+' | '+r['market']+'\n'+r['selection_id'][-6:]+' '+r['side']+' '+str(r['threshold'])+' | actual '+str(r['actual_result'])+' '+r['settlement_status'] if r else 'UNFILLED — evidence missing'),10)
    text((479,379,836,407),'PLATINUM — 3 SLOTS',16)
    for i in range(3):
        r=rows('PLATINUM')[i] if i<len(rows('PLATINUM')) else None
        text((479,416+i*37,836,449+i*37),str(i+1)+'. '+(label(r)+' | '+r['market']+'\n'+r['selection_id'][-6:]+' '+r['side']+' '+str(r['threshold'])+' | actual '+str(r['actual_result']) if r else 'UNFILLED — evidence missing'),11)
    text((480,562,836,589),'EVIDENCE KEY',16,'#7dcdf0')
    for i,line in enumerate(['Verified outcome ≠ verified offer','Reconstructed threshold: not a book quote','Gold is a hindsight category, not confidence','Parlays reference board IDs and tier indices','Shared game exposure stays in the dataset','No payout without settlement evidence']):
        text((480,596+i*18,836,614+i*18),line,11)
    text((29,749,836,775),'SILVER BOARD — 20 UNIQUE PLAYERS / 3 TIERS',16)
    text((29,777,836,797),'ID / PLAYER / STAT                       TIER 1 / TIER 2 / TIER 3           RESULT',11,'#f3d269')
    for i in range(20):
        r=rows('PROPS')[i] if i<len(rows('PROPS')) else None
        value=(str(i+1)+'. '+label(r)+' / '+r['stat']+' | '+ '/'.join(str(x['threshold']) for x in r['tiers'])+' | 3/3') if r else str(i+1)+'. UNFILLED — participation, final statistic and three thresholds missing'
        text((29,800+i*18,836,818+i*18),value,11)
    text((29,1187,835,1205),'PARLAY BUILDER — BOARD REFERENCES',12,'#78d4ff')
    for i,(p,n) in enumerate(zip(board['parlays'],(5,6,7))):
        x=30+i*270;text((x,1208,x+260,1235),str(n)+'-LEG PARLAY',17,'#f3d269')
        for j in range(n):
            leg=p['legs'][j] if j<len(p['legs']) else None
            value=(leg['selection_id']+' / '+str(leg['tier'])) if leg else str(j+1)+'. UNFILLED'
            text((x,1240+j*22,x+260,1262+j*22),value,11)
        text((x,1395,x+260,1424),p['status'],11,'#73c9ed')
    text((29,1453,836,1476),'PROJECT FAMILY | '+board['requested_date']+' | America/New_York',13,'#f3d269')
    text((29,1481,836,1504),'PARTIAL — NOT A PERFECT SHEET' if not audit['complete_perfect'] else 'ALL DISPLAYED WINNING CLAIMS CHECKED',13)
    text((29,1506,836,1525),'Retrospective content never certifies a pregame prediction or sportsbook ticket.',11)
    path=Path(output);path.parent.mkdir(parents=True,exist_ok=True);im.save(path)
    layout={'reference_sha256':spec['sha256'],'output_size':[1728,3072], 'rows':len(board['rows']),
            'footer_present':True,'text_boxes':boxes,'no_overflow':True,
            'reference_skin_retained':True,'visual_approval':'NOT_INDEPENDENTLY_REVIEWED','validation':audit}
    path.with_suffix('.layout.json').write_text(json.dumps(layout,indent=2))
    path.with_suffix('.html').write_text('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>FL03 COA</title><style>body{margin:0;background:#030a12;color:white;font:16px sans-serif}main{overflow:auto}img{width:864px;height:auto;max-width:none}p{padding:12px}</style><p>Full-height portrait. Scroll or zoom to read; no rows cropped.</p><main><img alt="'+html.escape(board['content_mode']+' '+board['requested_date'])+'" src="'+path.name+'"></main>')
    return layout
