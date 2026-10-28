"""Populate exact V2 artwork with bounded, source-bound research data."""
import hashlib,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

MASTER='194de5efd1fdde5cdcbb254d5560f4af8c81f7ec19550d113a73fc24288f94dc'
def render(board,reference,output):
    raw=Path(reference).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MASTER:raise ValueError('Wrong V2 master')
    im=Image.open(reference).convert('RGB');d=ImageDraw.Draw(im);boxes=[]
    def panel(b):d.rectangle(b,fill='#071422')
    def text(x,y,value,size=22,color='#eaf5ff',width=1060):
        font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',size)
        if d.textlength(value,font=font)>width:raise ValueError('Text overflow: '+value)
        d.text((x,y),value,font=font,fill=color);boxes.append({'x':x,'y':y,'text':value,'size':size})
    panel((948,9,1103,83));text(957,20,'28 OCT 2026',19,width=145);text(957,48,'RESEARCH',19,color='#ffcf53',width=145)
    panel((22,88,1098,109));text(110,89,'COLLEGE FOOTBALL / NFL / NBA / NHL — ONE CROSS-SPORT DIAMOND',18)
    panel((193,145,1100,198));text(200,149,'NOT ISSUED — FORTRESS HOLD',27,color='#80dcff',width=890)
    text(200,181,'Best across all four sports. Football evaluation still pending.',17,width=890)
    panel((721,111,1100,148));text(739,117,'PREGAME PAPER PILOT',24,color='#ffcf53',width=360)
    panel((22,244,621,551));text(35,248,'FOUR-SPORT DAILY COMPETITION',24,color='#ffcf53',width=575)
    for i,line in enumerate(['COLLEGE FOOTBALL — team markets / pending','NFL — team + player markets / pending','NBA — 3 paper forecasts + 1 abstention','NHL — 4 conditional paper forecasts','Diamond = best-supported eligible play.','No sport is excluded or guaranteed a slot.','Full comparison incomplete: no winner yet.']):
        text(35,290+i*34,line,20,width=575)
    panel((638,247,1100,379));text(655,256,'NO CLEARED PLATINUM PICKS',22,width=440)
    text(655,298,'7 forecasts / 1 abstention',23,color='#80dcff',width=440)
    text(655,338,'Prospective results: PENDING',21,width=440)
    panel((638,414,1100,552));text(655,419,'WHAT THE EVIDENCE SUPPORTS',21,color='#ffcf53',width=440)
    for i,line in enumerate(['CFB + NFL belong in the main decision.','Existing football research must be reused.','Current role not confirmed. Grade C.','NBA/NHL pilot is not the full slate.']):
        text(655,454+i*23,line,17,width=440)
    panel((730,590,1100,609));text(794,590,'8 selected / 7 forecasts',17,width=305)
    panel((22,608,1100,1046))
    for x,label in [(34,'PLAYER / TARGET'),(370,'SILVER'),(535,'GOLD'),(700,'PLATINUM'),(925,'MODEL P')]:text(x,608,label,20,color='#ffcf53',width=300)
    text(34,636,'Tier % = smoothed prior-history rate. Slider = frozen model P(target).',19)
    for i,c in enumerate(board['cases']):
        y=667+i*43
        if c.get('probability') is None:
            text(34,y,c['name']+' / 20+ PTS',19,width=325)
            text(365,y,'ABSTAIN — only 3 verified priors',21,color='#ffcf53',width=705)
            continue
        text(34,y,c['name']+' / '+c['target_label'],19,width=325)
        for x,t in zip([370,535,700],c['tiers']):
            text(x,y,str(t['threshold'])+'+ '+f"{100*t['beta1_1_rate']:.0f}%",20,width=155)
        text(925,y,f"{100*c['probability']:.1f}%",23,color='#80dcff',width=155)
        x1,x2=365,1080;yy=y+31
        d.line((x1,yy,x2,yy),fill='#a4aebb',width=5)
        x=round(x1+(x2-x1)*c['probability']);d.polygon([(x,yy-8),(x-7,yy+4),(x+7,yy+4)],fill='#66d5ff')
    text(365,1013,'0%',16);text(610,1013,'MODEL PROBABILITY',16);text(1030,1013,'100%',16,width=65)
    panel((22,1085,1100,1304));text(38,1094,'NO TICKETS / NO PRICES / NO JOINT PROBABILITY',25,color='#ffcf53')
    for i,line in enumerate(['College football, NFL, NBA and NHL compete for the same Diamond of the Day.','Weekly Diamond uses the same four-sport pool; no automatic sport preference.','CFB team moneyline/spread/total markets; existing no-college-player-props rule retained.','Current numeric rows below cover only the preserved NBA/NHL pilot.','Football forecasts and four-sport ranking remain pending evidence integration.','No forced Diamond, invented confidence, prices or parlay joint probability.']):
        text(38,1138+i*25,line,19,width=1040)
    panel((22,1320,1100,1390));text(34,1325,'SHAUN / '+board['frozen_display']+' / FORTRESS HOLD',21,color='#ffcf53')
    text(34,1355,'No wagering clearance. Availability UNKNOWN unless separately evidenced. No forced Diamond.',18)
    out=Path(output);out.parent.mkdir(parents=True,exist_ok=True);im.save(out)
    out.with_suffix('.layout.json').write_text(json.dumps({'master_sha256':MASTER,'size':list(im.size),'cases':len(board['cases']),'text_boxes':boxes,'overflow':False,'skin':'EXACT_V2_MASTER_DYNAMIC_EXAMPLES_MASKED'},indent=2)+'\n')
    return out
