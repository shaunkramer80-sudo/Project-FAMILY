import os,json,time
from pathlib import Path
from family_bridge import api,MODEL_ID
from publish_snapshot import TARGET,publish
key=os.environ["OPEN_WEBUI_API_KEY"]
print("PUBLISHED",json.dumps(publish(True)),flush=True)
record=api(TARGET,key,"/api/v1/models/export?ids="+MODEL_ID)[0]
assert record["meta"]["toolIds"]==["family_operations"]
assert "PHONE AND ACCOUNT ACCESS" in record["params"]["system"]
tool=api(TARGET,key,"/api/v1/tools/id/family_operations")
assert len(tool["specs"])==7
stamp=int(time.time())
text=(Path(__file__).parent/"OPERATIONS_READY.md").read_text()
m={"id":"ready","parentId":None,"childrenIds":[],"role":"assistant","content":text,"model":MODEL_ID,"done":True,"timestamp":stamp}
r=api(TARGET,key,"/api/v1/chats/new",{"chat":{"title":"FAMILY — START HERE","models":[MODEL_ID],"params":{},"history":{"messages":{"ready":m},"currentId":"ready"},"messages":[m],"timestamp":stamp*1000},"folder_id":None})
print("READY_CHAT",TARGET+"/c/"+r["id"],flush=True)
print("KNOWLEDGE_COLLECTIONS",len(record["meta"].get("knowledge") or []),flush=True)
