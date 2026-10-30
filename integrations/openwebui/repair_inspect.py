import os,json,re
from family_bridge import api,MODEL_ID
from publish_snapshot import TARGET
key=os.environ["OPEN_WEBUI_API_KEY"]
def safe(v):
 s=json.dumps(v,ensure_ascii=False)
 s=re.sub(r'(?:sk-[A-Za-z0-9_-]+|github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9_]+|eyJ[A-Za-z0-9_.-]+)', '[REDACTED]',s)
 return s[:2600]
c=api(TARGET,key,"/api/v1/chats/137863ed-903c-4a03-997a-09c3edd4ead5")
chat=c.get("chat",c)
msgs=chat.get("history",{}).get("messages",{})
print("CHAT_MESSAGE_COUNT",len(msgs))
for mid,m in msgs.items():
 if m.get("role")!="assistant": continue
 text=json.dumps(m,ensure_ascii=False)
 if "get_file_contents" in text or "list_branches" in text:
  print("ASSISTANT_KEYS",list(m))
  for k in ["tool_calls","tool_results","content","statusHistory","sources"]:
   if k in m:
    v=m[k]
    if k=="content":
     s=str(v)
     # Tool details are embedded as HTML details in persisted messages.
     matches=list(re.finditer("get_file_contents",s))
     for x in matches: print("FILE_CALL_CONTEXT",safe(s[max(0,x.start()-700):x.start()+1900]))
    else: print(k,safe(v))
record=api(TARGET,key,"/api/v1/models/export?ids="+MODEL_ID)[0]
print("MODEL_META",safe({k:v for k,v in record.get("meta",{}).items() if k in ["toolIds","capabilities"]}))
o=api(TARGET,key,"/openapi.json")
print("RELEVANT_ENDPOINTS",safe({p:list(v) for p,v in o.get("paths",{}).items() if ("tool" in p or "config" in p) and not "oauth" in p}))
