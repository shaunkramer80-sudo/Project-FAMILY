"""Deterministic review rendering from the exact same organization projection."""
import html,json,math
from .sitrep import COLORS,LEGEND

def render_svg(snapshot):
 esc=lambda x:html.escape(str(x),quote=True)
 nodes={n['id']:n for n in snapshot['nodes']}
 out=['<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="2050" viewBox="0 0 1500 2050">','<rect width="1500" height="2050" fill="#0c1420"/>','<style>text{font-family:DejaVu Sans,sans-serif;fill:#edf2f8} .small{font-size:19px}.body{font-size:22px}.title{font-size:29px;font-weight:bold}</style>']
 def text(x,y,s,cl='body',anchor='start'):out.append(f'<text x="{x}" y="{y}" class="{cl}" text-anchor="{anchor}">{esc(s)}</text>')
 def line(x1,y1,x2,y2):out.append(f'<path d="M{x1},{y1} L{x2},{y2}" stroke="#bac6d4" stroke-width="2" fill="none" stroke-dasharray="7 6"/>')
 def dot(x,y,n):out.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{COLORS[n["status"]]}"/>')
 text(60,58,'PROJECT FAMILY  /  ORGANIZATION + CODE SITREP','title');text(60,96,'FL19 • SHAUN • '+snapshot.get('evidence_lane','UNKNOWN')+' • Wiring review')
 text(60,132,'Status reflects stated evidence scope. Dashed routes = intended ownership, not live links.','small')
 cx,cy,r=750,590,415
 for start,label in [(150,'SHAUN'),(270,'CLINT'),(390,'SHAY')]:
  a,b=map(math.radians,[start,start+120]);x1,y1=cx+r*math.cos(a),cy+r*math.sin(a);x2,y2=cx+r*math.cos(b),cy+r*math.sin(b)
  out.append(f'<path d="M{cx},{cy} L{x1},{y1} A{r},{r} 0 0 1 {x2},{y2} Z" fill="#142232" stroke="#b29962" stroke-width="2"/>')
 for label,x,y in [('SHAUN',480,400),('CLINT',1020,400),('SHAY',750,900)]:
  line(cx,cy,x,y);out.append(f'<rect x="{x-125}" y="{y-35}" width="250" height="80" rx="18" fill="#192c40" stroke="#b29962"/>');text(x,y,label,'title','middle');text(x,y+29,{'SHAUN':'CREATE / UNDERSTAND','CLINT':'CHALLENGE / OPERATE','SHAY':'CONVERGE / RESOURCE'}[label],'small','middle')
 out.append('<rect x="555" y="465" width="390" height="260" rx="24" fill="#0a1522" stroke="#b29962" stroke-width="3"/>')
 text(750,505,'TREE OF KNOWLEDGE','title','middle');text(750,536,'Shared • compartmentalized','small','middle')
 for i,key in enumerate(['CASE_ROOT','BLIND_BRANCHES','CONVERGENCE','KNOWLEDGE_RETURN']):
  n=nodes[key];y=575+i*36;dot(585,y-7,n);text(605,y,n['label'],'small')
 text(750,1040,'REPEAT → CHALLENGE → REVIEW → LEARN  /  FINITE TIME + ROUND BUDGET','body','middle')
 # Equal command columns derive their contents, never a second manually maintained chart.
 for col,sector in enumerate(snapshot['command_sectors']):
  x=45+col*490;y=1085
  out.append(f'<rect x="{x}" y="{y}" width="460" height="500" rx="15" fill="#142232" stroke="#b29962"/>');text(x+24,y+42,sector,'title')
  children=[n for n in snapshot['nodes'] if n['parent']==sector]
  for index,n in enumerate(children):
   yy=y+88+index*66;dot(x+24,yy-7,n);text(x+42,yy,'STRATEGY / RESOURCES' if n['id']=='STRATEGY' else n['label'],'body');text(x+24,yy+28,' / '.join(n['members']),'small')
  if sector=='SHAY':
   text(x+24,y+195,'No invented direct reports.','small');text(x+24,y+235,'Two-of-three decision record','small');text(x+24,y+267,'does not grant release.','small')
 text(60,1640,'SHARED CENTER + INDEPENDENT CONTROLS','title')
 text(60,1680,'BILL • independent validator   |   NOAH • auditor   |   BRANDON • vault custody')
 text(60,1718,'FORGE / PRISM / SENTINEL / VAULT / COMMAND RECORDS / SHAY SYSTEM','small')
 text(60,1756,'Guardians: direct SHAUN / CLINT reporting protected. ORACLE: two blind compartments.','small')
 text(60,1810,'UNRESOLVED — NO SILENT REASSIGNMENT OR APPROVAL','title')
 text(60,1850,'SCOUT: CLINT chart placement vs NED / PRESTON human-benefit record.','body')
 text(60,1888,'ETHICS: conflicting authority records; signer unresolved. Independent controls retained.','small')
 for i,(status,label) in enumerate(LEGEND.items()):
  x=60+(i%3)*480;y=1940+(i//3)*36;dot(x,y-6,{'status':status});text(x+18,y,status+' • '+label,'small')
 text(60,2030,'Review only • No deployment, authenticated approvals, agent execution or performance claim.','small')
 out.append('</svg>');return ''.join(out)

def render_html(snapshot):
 svg=render_svg(snapshot)
 details=''.join('<details><summary>'+html.escape(n['label']+' — '+n['status'])+'</summary><pre>'+html.escape(json.dumps(n,indent=2))+'</pre></details>' for n in snapshot['nodes'])
 return '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>FAMILY organization and SITREP review</title><style>body{background:#0c1420;color:#edf2f8;font:18px system-ui;margin:0}svg{width:100%;height:auto}section{padding:24px}details{padding:12px;border-bottom:1px solid #405064}pre{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}</style>'+svg+'<section><h2>Evidence details</h2><p>Source presence alone is yellow. Green verifies retained case records or local adapter execution receipts with rechecked sources in the stated lane. It does not authenticate sources, people, live connectivity or independent approval.</p>'+details+'</section>'
