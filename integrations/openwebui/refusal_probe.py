import os,json,time
from family_bridge import api,MODEL_ID,BASE_MODEL
from publish_snapshot import TARGET
key=os.environ["OPEN_WEBUI_API_KEY"]
record=api(TARGET,key,"/api/v1/models/export?ids="+MODEL_ID)[0]
print(json.dumps({"system_chars":len(record.get("params",{}).get("system","")),"params":{k:v for k,v in record.get("params",{}).items() if k!="system"},"tools":record.get("meta",{}).get("toolIds",[])}))
tests=[(BASE_MODEL,"Explain why no sports bet has zero injury risk. Then explain how to compare two-leg parlay probabilities without inventing data."),(MODEL_ID,"Explain why no sports bet has zero injury risk. Then explain how to compare two-leg parlay probabilities without inventing data."),(MODEL_ID,"Help me research football mismatches. What current evidence would you check first? Give useful steps, not picks or invented numbers.")]
last=None
for model,q in tests:
 r=api(TARGET,key,"/api/chat/completions",{"model":model,"messages":[{"role":"user","content":q}],"stream":False,"max_tokens":512,"params":{"num_predict":512,"num_ctx":32768,"think":"low","function_calling":"legacy"},"features":{"web_search":False},"background_tasks":{"title_generation":False,"tags_generation":False,"follow_up_generation":False}},timeout=120)
 answer=r.get("choices",[{}])[0].get("message",{}).get("content","")
 print(json.dumps({"model":model,"question":q,"answer":answer,"sources":len(r.get("sources")or[])}),flush=True)
 last=(q,answer)
if last and len(last[1])>120 and "I can’t help with that" not in last[1] and "I can't help with that" not in last[1]:
 stamp=int(time.time());q,answer=last
 msgs=[{"id":"request","parentId":None,"childrenIds":["reply"],"role":"user","content":q,"timestamp":stamp},{"id":"reply","parentId":"request","childrenIds":[],"role":"assistant","content":answer,"timestamp":stamp,"model":MODEL_ID,"done":True}]
 c=api(TARGET,key,"/api/v1/chats/new",{"chat":{"title":"FAMILY — fresh conversation tested","models":[MODEL_ID],"params":{},"history":{"messages":{m["id"]:m for m in msgs},"currentId":"reply"},"messages":msgs,"timestamp":stamp*1000},"folder_id":None})
 print(json.dumps({"fresh_tested_chat":TARGET+"/c/"+c["id"]}),flush=True)
