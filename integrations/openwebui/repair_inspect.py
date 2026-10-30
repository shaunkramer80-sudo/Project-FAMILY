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

for m in msgs.values():
 if m.get("role")=="assistant" and "get_file_contents" in json.dumps(m):
  out=m.get("output")
  print("OUTPUT_TYPE",type(out).__name__)
  if isinstance(out,list):
   for item in out:
    if "get_file_contents" in json.dumps(item) or item.get("type") in ("function_call_output","tool_result"):
     print("OUTPUT_ITEM",safe(item))
  else: print("OUTPUT",safe(out))
cfg=api(TARGET,key,"/api/v1/configs/tool_servers")
print("CONNECTIONS",safe([{k:v for k,v in c.items() if k not in ("key","headers")} for c in cfg.get("TOOL_SERVER_CONNECTIONS",[])]))
