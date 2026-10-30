import csv
import io
import json
from urllib.request import Request,build_opener
from install_operations import api,MODEL_ID,TARGET,KEY,TOOL,ROOT,test_chat,tool_value
from family_bridge import NoRedirect

source=(ROOT/'family_operations.py').read_text()
api(TARGET,KEY,'/api/v1/tools/id/'+TOOL+'/update',{'id':TOOL,'name':'FAMILY Operations','content':source,'meta':{'description':'Project files, verified calculations, live game context, real downloads and evidence-backed learning.'},'access_grants':[]})
assert api(TARGET,KEY,'/api/v1/tools/id/'+TOOL)['content']==source
record=api(TARGET,KEY,'/api/v1/models/export?ids='+MODEL_ID)[0]
record['params']['system']=(ROOT.parent/'OPERATIONS_PROMPT.md').read_text()
api(TARGET,KEY,'/api/v1/models/import',{'models':[record]})
message,chat=test_chat('FAMILY — complete live schedule verified','Use current_games for sport nba, date 20261030. State its exact game_count and provide its complete_schedule download link. Keep this response to three short lines; do not enumerate games or give probabilities.')
live=tool_value(message,'current_games')
assert live['status']=='FETCHED' and live['game_count']==len(live['games']) and live['complete_schedule']['status']=='SAVED'
url=live['complete_schedule']['download_url']
assert str(live['game_count']) in message.get('content','') and url in message.get('content','')
with build_opener(NoRedirect()).open(Request(url,headers={'x-api-key':KEY,'User-Agent':'Project-FAMILY-Operations-Installer/1.0'}),timeout=30) as r:
    rows=list(csv.DictReader(io.StringIO(r.read().decode())))
assert len(rows)==live['game_count']
print('COMPLETE_SCHEDULE_VERIFIED',json.dumps({'games':len(rows),'chat':TARGET+'/c/'+chat,'file':url,'source':live['source_url']}),flush=True)
event=live['games'][0]['event_id']
detail_message,detail_chat=test_chat('FAMILY — game context verified','Use game_details for sport nba and event_id '+event+'. State the event and whether provider injury data are present. Missing information must remain UNKNOWN. Do not fetch other events or give picks.')
details=tool_value(detail_message,'game_details')
assert details['status']=='FETCHED' and details['header']['id']==event
print('GAME_CONTEXT_VERIFIED',json.dumps({'event':event,'chat':TARGET+'/c/'+detail_chat,'injury_data_present':bool(details.get('injuries'))}),flush=True)
