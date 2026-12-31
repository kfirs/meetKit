"""Provider-neutral manual connector adapter for the local enrolled-agent reference.
It never wakes an external agent, sends outbound HTTP, accepts an arbitrary
request ID, or supplies a tool with a credential. The host explicitly supplies
an already verified subject and manual recipient acceptance. Local ASGI only.
"""
import httpx,hmac
from .local_selected_transcript_enrollment import PREFIX,PAIR,GRANT,PAGE,principal
from .selected_transcript_transport import canonical,parse,digest,validate_receipt,token_hash,exact,uid,require
from .selected_transcript_mcp import create_local_selected_transcript_mcp

class LocalEnrolledAgentInbox:
    def __init__(self,app,verified_principal,agent_token,*,enabled=False):
        principal(verified_principal);token_hash(agent_token)
        self._app=app;self.principal=verified_principal;self._token=agent_token;self._enabled=enabled is True
    async def _post(self,operation,body):
        require(self._enabled and operation in ('invitations','accept','agent-available'))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self._app,client=('127.0.0.1',50000)),
                base_url='http://localhost',follow_redirects=False,trust_env=False,timeout=10) as client:
            async with client.stream('POST',PREFIX+'/'+operation,content=canonical(body),headers={
                'Authorization':'Bearer '+self._token,'Content-Type':'application/json','Idempotency-Key':digest(body)}) as response:
                require(response.status_code==200 and response.headers.get('cache-control')=='no-store'
                        and response.headers.get('content-type','').split(';')[0]=='application/json')
                buf=bytearray()
                async for chunk in response.aiter_bytes():
                    require(len(buf)+len(chunk)<=128*1024);buf.extend(chunk)
        return parse(bytes(buf))
    @staticmethod
    def _slot(slot):
        exact(slot,GRANT+('state','confirm_by','duration_seconds','expires_at'))
        for k in ('owner_id','agent_config_id','enrollment_id'):uid(slot[k])
        principal(slot['agent_principal'])
        require(slot['state'] in ('pending_agent','pending_owner') and slot['expires_at']==0
                and type(slot['expires_at']) is int and type(slot['confirm_by']) is int and slot['confirm_by']>0
                and type(slot['duration_seconds']) is int and 60<=slot['duration_seconds']<=7*86400)
    async def invitations(self):
        response=await self._post('invitations',{'agent_principal':self.principal})
        exact(response,('invitations','more'));require(type(response['more']) is bool and type(response['invitations']) is list and len(response['invitations'])<=PAGE)
        for slot in response['invitations']:self._slot(slot);require(slot['agent_principal']==self.principal)
        return response
    async def accept(self,reviewed_invitation,*,explicit_agent_approval=False):
        require(explicit_agent_approval is True);self._slot(reviewed_invitation)
        current=await self.invitations()
        require(any(hmac.compare_digest(canonical(x),canonical(reviewed_invitation)) for x in current['invitations']))
        result=await self._post('accept',{k:reviewed_invitation[k] for k in GRANT})
        self._slot(result);require(result['state']=='pending_owner' and all(result[k]==reviewed_invitation[k] for k in GRANT+('confirm_by','duration_seconds')))
        return result
    async def pending(self,approved_pair):
        exact(approved_pair,PAIR);require(approved_pair['agent_principal']==self.principal)
        uid(approved_pair['owner_id']);uid(approved_pair['agent_config_id'])
        response=await self._post('agent-available',approved_pair)
        exact(response,('requests','more'));require(type(response['more']) is bool and type(response['requests']) is list and len(response['requests'])<=PAGE)
        for receipt in response['requests']:
            validate_receipt(receipt);require(all(receipt[k]==approved_pair[k] for k in PAIR))
        return response
    async def bind_manual_run(self,approved_pair,reviewed_receipt,*,explicit_manual_run=False):
        require(explicit_manual_run is True);validate_receipt(reviewed_receipt)
        current=await self.pending(approved_pair)
        require(any(hmac.compare_digest(canonical(x),canonical(reviewed_receipt)) for x in current['requests']))
        # Host SDK binding takes an exact consented receipt, never arbitrary
        # model-controlled scope/credentials. Server itself rechecks revocation.
        return create_local_selected_transcript_mcp(self._app,reviewed_receipt,self._token,enabled=True)
