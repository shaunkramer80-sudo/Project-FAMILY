"""Publish the reviewed brief, without any model call or new credential."""
import os
from pathlib import Path
import time
from runner import APP, http

def main():
    source=Path('family_research/nfl_information_v1/REVIEWED_RESEARCH_BRIEF.md')
    content=source.read_text()
    if len(content)>12000:raise ValueError('Reviewed brief too large')
    stamp=int(time.time())
    messages=[{'id':'nfl-info-request','parentId':None,'childrenIds':['nfl-info-result'],'role':'user',
               'content':'Show the reviewed NFL information upgrade and next research tests.','timestamp':stamp},
              {'id':'nfl-info-result','parentId':'nfl-info-request','childrenIds':[],'role':'assistant',
               'content':content,'timestamp':stamp,'model':'shotime-family','done':True}]
    result=http(APP+'/api/v1/chats/new',{'x-api-key':os.environ['OPEN_WEBUI_API_KEY']},
        {'chat':{'title':'FAMILY — NFL information ready','models':['shotime-family'],'params':{},
          'history':{'messages':{m['id']:m for m in messages},'currentId':'nfl-info-result'},
          'messages':messages,'timestamp':stamp*1000},'folder_id':None})
    import json
    print(json.dumps({'status':'REVIEWED_NFL_BRIEF_DELIVERED','chat_url':APP+'/c/'+result['id'],'model_requests':0}),flush=True)

if __name__=='__main__':main()
