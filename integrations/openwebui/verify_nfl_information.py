#!/usr/bin/env python3
"""One factual recall check; source retrieval and answer accuracy are separate."""
import json
import os
from family_bridge import MODEL_ID, api
from publish_snapshot import TARGET

def main():
    key = os.environ["OPEN_WEBUI_API_KEY"]
    record = api(TARGET,key,"/api/v1/models/export?ids="+MODEL_ID)[0]
    ids=[x["id"] for x in (record.get("meta",{}).get("knowledge") or [])
         if x.get("name")=="PROJECT FAMILY — Full Record" and x.get("type")=="collection"]
    if len(ids)!=1: raise RuntimeError("Missing dedicated knowledge collection")
    result=api(TARGET,key,"/api/v1/retrieval/query/collection",{
        "collection_names":ids,"query":"NFL INFO RECEIPT MARKER",
        "k":5,"hybrid":False})
    source_hit="FAMILY-NFL-INFORMATION-20261029-MISMATCH-36" in json.dumps(result)
    schema={"type":"object","properties":{
        "source_rows":{"type":"integer"},"ngs_2024_complete":{"type":"boolean"},
        "proven_profitable_edge":{"type":"boolean"}},
        "required":["source_rows","ngs_2024_complete","proven_profitable_edge"],
        "additionalProperties":False}
    response=api(TARGET,key,"/api/chat/completions",{
        "model":MODEL_ID,"stream":False,
        "messages":[{"role":"user","content":
            "Read the newly acquired FAMILY NFL information brief and source guide. "
            "Return its TOTAL ACQUIRED SOURCE ROWS across player stats plus NextGen plus participation, whether the captured 2024 NextGen "
            "data is a complete season, and whether this pack proves a profitable "
            "betting edge. Use attached source facts; do not count knowledge documents. "
            "Return only JSON with source_rows, ngs_2024_complete, proven_profitable_edge."}],
        "response_format":{"type":"json_schema","json_schema":{"name":"nfl_info_recall","schema":schema,"strict":True}},
        "max_tokens":1024,
        "params":{"num_predict":1024,"think":"low","format":schema,"function_calling":"legacy"},
        "features":{"web_search":False},
        "background_tasks":{"title_generation":False,"tags_generation":False,"follow_up_generation":False}},
        timeout=120)
    content=response.get("choices",[{}])[0].get("message",{}).get("content","")
    try: observed=json.loads(content)
    except (ValueError,TypeError): observed={}
    passed=(source_hit and observed.get("source_rows")==106069
            and observed.get("ngs_2024_complete") is False
            and observed.get("proven_profitable_edge") is False)
    print(json.dumps({"status":"NFL_INFORMATION_FACTUAL_RECALL_VERIFIED" if passed else "NFL_INFORMATION_FACTUAL_RECALL_INCOMPLETE",
        "source_probe_hit":source_hit,"observed":observed if set(observed)<=set(schema["properties"]) else {},
        "completion_requests":1,"answer_characters":len(content),
        "retrieved_source_count":len(response.get("sources") or [])}),flush=True)
    return 0 if passed else 1
if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as e:
        print(json.dumps({"status":"NFL_INFORMATION_FACTUAL_RECALL_INCOMPLETE","error_type":type(e).__name__}),flush=True)
        raise SystemExit(1)
