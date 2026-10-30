import os,json,time,uuid
from family_bridge import api,MODEL_ID
from publish_snapshot import TARGET,publish
key=os.environ["OPEN_WEBUI_API_KEY"]
print("PUBLISH",json.dumps(publish(True,backup_dir="repair-backup")),flush=True)
stamp=int(time.time())
# One genuine model/tool test. Poll persisted output; cancel on deadline.
q="Read family_research/nfl_information_v1/phone_repair/SF_USAGE_RESULT.json on main in shaunkramer80-sudo/Project-FAMILY using the GitHub tool. Return only a JSON object copying the file summary_counts object exactly. Do not reinterpret counts, list branches, or ask questions."
uid=uuid.uuid4().hex;aid=uuid.uuid4().hex
msgs=[{"id":uid,"role":"user","content":q,"parentId":None,"childrenIds":[aid],"timestamp":stamp},{"id":aid,"role":"assistant","content":"","parentId":uid,"childrenIds":[],"model":MODEL_ID,"done":False,"timestamp":stamp}]
testchat=api(TARGET,key,"/api/v1/chats/new",{"chat":{"title":"FAMILY — repaired file-read test","models":[MODEL_ID],"params":{},"history":{"messages":{m["id"]:m for m in msgs},"currentId":aid},"messages":msgs,"timestamp":stamp*1000},"folder_id":None})
tid=testchat["id"]
res=api(TARGET,key,"/api/chat/completions",{"model":MODEL_ID,"messages":[{"role":"user","content":q}],"stream":True,"chat_id":tid,"id":aid,"session_id":"family-repair-"+uuid.uuid4().hex,"tool_ids":["server:mcp:family_github"],"params":{"num_predict":600,"num_ctx":32768,"think":"low","function_calling":"native"},"features":{"web_search":False,"code_interpreter":False},"background_tasks":{"title_generation":False,"tags_generation":False,"follow_up_generation":False}},timeout=30)
print("TEST_STARTED",json.dumps(res),flush=True)
task=res.get("task_id")
deadline=time.time()+100
message={}
while time.time()<deadline:
 state=api(TARGET,key,"/api/v1/chats/"+tid)
 message=state.get("chat",state).get("history",{}).get("messages",{}).get(aid,{})
 calls=[x for x in message.get("output",[]) if x.get("type")=="function_call"]
 if message.get("done") or len(calls)>2:break
 time.sleep(3)
if not message.get("done"):
 api(TARGET,key,"/api/tasks/chat/"+tid+"/stop",{})
 print("TEST_STOPPED_AT_LIMIT",flush=True)
out=message.get("output",[])
print("TEST_TOOL_CALLS",json.dumps([{k:x.get(k) for k in ("name","arguments","status")} for x in out if x.get("type")=="function_call"]),flush=True)
for x in out:
 if x.get("type")=="function_call_output":
  print("TEST_TOOL_RESULT",json.dumps(x)[:2000],flush=True)
print("TEST_ANSWER",message.get("content","")[:2500],flush=True)
print("TEST_CHAT",TARGET+"/c/"+tid,flush=True)

answer=message.get("content","").strip()
if answer.startswith("```"):
 answer=answer.split("\n",1)[1].rsplit("```",1)[0].strip()
actual=json.loads(answer)
expected={"eligible_player_games":46,"flagged_player_games":5,"flagged_above_six_game_yard_baseline":2,"flagged_not_above_six_game_yard_baseline":3}
assert actual==expected, "Count verification failed"
assert any(x.get("type")=="function_call" and x.get("status")=="completed" and x.get("name")=="family_github_get_file_contents" for x in out), "No completed actual file read"
print("REPAIR_VERIFICATION_PASSED",flush=True)
