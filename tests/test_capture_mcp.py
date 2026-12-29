"""Actual SDK ClientSession + local ASGI and file-backed synthetic journal."""
import asyncio
from base64 import b64decode
from dataclasses import replace
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.shared.exceptions import McpError

import test_capture_transport as transport
import test_capture_only_journey as journey
from backend.capture_mcp import create_local_capture_mcp_reference, MAX_MCP_CHUNK
from backend.capture_transport import create_local_capture_test_app
from backend.control_transport import TestCredential


class MCPTests(transport.TransportTests):
    test_full_wire_journey_exact_chunks_and_return=None
    test_partial_then_complete_and_conflicting_retries=None
    test_pending_recovery_not_attested_over_wire=None
    test_recipient_roles_range_and_oversize_denied=None
    test_revoke_and_expiry_fence_every_wire_operation=None

    def server(self,d,who="agent",enabled=True,http_enabled=True,cred=None):
        app=create_local_capture_test_app(self.coord,self.credentials,enabled=http_enabled)
        return create_local_capture_mcp_reference(app,cred or TestCredential(self.actors[who],self.tokens[who]),
                                                  d,enabled=enabled)

    def bound(self,d):
        return {"meeting_id":d.meeting_id,"correlation_id":d.correlation_id,"sealed_revision":d.sealed_revision}

    async def call(self,c,name,b,ok=True):
        r=await c.call_tool(name,arguments=b)
        self.assertEqual(bool(r.isError),not ok,str(r.content)[:300])
        serial=r.model_dump_json()
        for token in self.tokens.values():self.assertNotIn(token,serial)
        if not ok:
            self.assertEqual(r.content[0].text,"capture_request_denied")
            return None
        return r.structuredContent

    async def bind_claim(self,c,d):
        b=self.bound(d)
        h=await self.call(c,"resolve_capture",b)
        self.assertEqual(h["doorbell"]["meeting_id"],d.meeting_id)
        seal={**b,"sealed_digest":h["sealed_digest"]}
        await self.call(c,"claim_capture",seal,False)
        await self.call(c,"read_capture_manifest",seal,False)
        for _ in range(2):await self.call(c,"acknowledge_capture",seal)
        for _ in range(2):await self.call(c,"claim_capture",seal)
        return seal

    def test_sdk_full_agent_capture_return_retry(self):
        d=self.ready()
        async def run():
            async with create_connected_server_and_client_session(self.server(d)) as c:
                names={t.name for t in (await c.list_tools()).tools}
                self.assertEqual(names,{"resolve_capture","acknowledge_capture","claim_capture",
                    "read_capture_manifest","read_capture_original","return_capture_insights"})
                with self.assertRaises(McpError):await c.list_resources()
                with self.assertRaises(McpError):await c.list_prompts()
                seal=await self.bind_claim(c,d)
                m=await self.call(c,"read_capture_manifest",seal)
                self.assertEqual({i["item_id"] for i in m["items"]},set(self.selected))
                raw=b""
                for pos in range(0,len(self.wav),MAX_MCP_CHUNK):
                    b={**seal,"item_id":self.audio,"offset":pos,"limit":MAX_MCP_CHUNK}
                    r=await self.call(c,"read_capture_original",b)
                    chunk=b64decode(r["data_base64"],validate=True)
                    self.assertEqual(r["length"],len(chunk));self.assertLessEqual(len(chunk),MAX_MCP_CHUNK)
                    raw+=chunk
                self.assertEqual(journey.sha(raw),journey.sha(self.wav))
                p=await self.call(c,"read_capture_original",{**seal,"item_id":self.photo,"offset":0,"limit":MAX_MCP_CHUNK})
                self.assertEqual(b64decode(p["data_base64"]),self.png)
                await self.call(c,"read_capture_original",{**seal,"item_id":self.hidden_photo,"offset":0,"limit":1},False)
                await self.call(c,"read_capture_original",{**seal,"item_id":self.audio,"offset":0,"limit":MAX_MCP_CHUNK+1},False)
                result=self.result_body(seal)
                a=await self.call(c,"return_capture_insights",result)
                self.assertEqual(a["phase"],"complete")
                self.assertEqual(await self.call(c,"return_capture_insights",result),a)
                await self.call(c,"return_capture_insights",{**result,"result_id":journey.uid()},False)
                await self.call(c,"read_capture_manifest",seal,False)
        asyncio.run(run())
        result=self.coord.owner_results(self.owner,self.mid)[0]
        self.assertTrue(result.confirmed)
        self.assertEqual(result.payload.summary,"External synthetic notes")

    def test_sdk_explicit_binding_wrong_principal_disabled_and_errors_redacted(self):
        d=self.ready();b=self.bound(d)
        async def run():
            for who in ("other","foreign"):
                async with create_connected_server_and_client_session(self.server(d,who)) as c:
                    await self.call(c,"resolve_capture",b,False)
            for server in (self.server(d,enabled=False),self.server(d,http_enabled=False),
                           self.server(d,cred=TestCredential(self.agent,"A"*43))):
                async with create_connected_server_and_client_session(server) as c:
                    await self.call(c,"resolve_capture",b,False)
            async with create_connected_server_and_client_session(self.server(d)) as c:
                for bad in ({**b,"meeting_id":journey.uid()},{**b,"correlation_id":journey.uid()},
                            {**b,"sealed_revision":False},{**b,"secret_field":self.tokens["owner"]}):
                    await self.call(c,"resolve_capture",bad,False)
                await self.call(c,"owner_history",b,False)
                h=await self.call(c,"resolve_capture",b)
                await self.call(c,"acknowledge_capture",{**b,"sealed_digest":"0"*64},False)
                forged=replace(d,meeting_id=journey.uid())
                fake=self.bound(forged)
                async with create_connected_server_and_client_session(self.server(forged)) as other:
                    await self.call(other,"resolve_capture",fake,False)
                    await self.call(other,"acknowledge_capture",{**fake,"sealed_digest":h["sealed_digest"]},False)
                self.assertFalse(self.coord.status(self.owner,d.correlation_id).acknowledged)
        with self.assertRaises(ValueError):self.server(d,"owner")
        asyncio.run(run())

    def test_sdk_revoke_and_expiry(self):
        d=self.ready()
        async def revoke():
            async with create_connected_server_and_client_session(self.server(d)) as c:
                seal=await self.bind_claim(c,d)
                self.coord.revoke_capture_consent(self.owner,self.mid)
                await self.call(c,"read_capture_manifest",seal,False)
                await self.call(c,"read_capture_original",{**seal,"item_id":self.audio,"offset":0,"limit":1},False)
                await self.call(c,"return_capture_insights",self.result_body(seal),False)
        asyncio.run(revoke())
        self.new_meeting()
        d=self.ready(agent_origin=False)
        async def expire():
            async with create_connected_server_and_client_session(self.server(d,"other")) as c:
                b=self.bound(d);h=await self.call(c,"resolve_capture",b)
                self.clock+=901
                await self.call(c,"acknowledge_capture",{**b,"sealed_digest":h["sealed_digest"]},False)
        asyncio.run(expire())

    def test_sdk_terminal_failure_exact_retry_only(self):
        d=self.ready()
        async def run():
            async with create_connected_server_and_client_session(self.server(d)) as c:
                seal=await self.bind_claim(c,d)
                failure={**seal,"sequence":1,"kind":"failed","processed_item_ids":[],"failure_code":"analysis_failed"}
                r=await self.call(c,"return_capture_insights",failure)
                self.assertEqual(r["phase"],"failed")
                self.assertEqual(await self.call(c,"return_capture_insights",failure),r)
                await self.call(c,"read_capture_manifest",seal,False)
                await self.call(c,"return_capture_insights",{**failure,"failure_code":"canceled"},False)
            async with create_connected_server_and_client_session(self.server(d)) as fresh:
                await self.call(fresh,"resolve_capture",self.bound(d),False)
                await self.call(fresh,"return_capture_insights",failure,False)
        asyncio.run(run())

    def test_same_server_reconnect_requires_own_resolve(self):
        d=self.ready();s=self.server(d);binding=self.bound(d)
        async def run():
            async with create_connected_server_and_client_session(s) as a:
                h=await self.call(a,"resolve_capture",binding)
                seal={**binding,"sealed_digest":h["sealed_digest"]}
            async with create_connected_server_and_client_session(s) as b:
                await self.call(b,"acknowledge_capture",seal,False)
                self.assertFalse(self.coord.status(self.owner,d.correlation_id).acknowledged)
                await self.call(b,"resolve_capture",binding)
                await self.call(b,"acknowledge_capture",seal)
            async with create_connected_server_and_client_session(s) as c:
                await self.call(c,"claim_capture",seal,False)
                await self.call(c,"resolve_capture",binding)
                await self.call(c,"claim_capture",seal)
        asyncio.run(run())

    def test_concurrent_sessions_have_separate_proofs(self):
        d=self.ready();s=self.server(d);binding=self.bound(d)
        async def run():
            async with create_connected_server_and_client_session(s) as a:
                async with create_connected_server_and_client_session(s) as b:
                    h=await self.call(a,"resolve_capture",binding)
                    seal={**binding,"sealed_digest":h["sealed_digest"]}
                    await asyncio.gather(self.call(a,"acknowledge_capture",seal),
                                         self.call(b,"acknowledge_capture",seal,False))
                    await self.call(a,"claim_capture",seal)
                    await self.call(b,"read_capture_manifest",seal,False)
                    await self.call(b,"resolve_capture",binding)
                    m=await self.call(b,"read_capture_manifest",seal)
                    self.assertEqual({i["item_id"] for i in m["items"]},set(self.selected))
                await self.call(a,"read_capture_manifest",seal)
            # No session registry survives either connection. A fresh ClientSession
            # must resolve even though earlier sessions claimed the handoff.
            async with create_connected_server_and_client_session(s) as c:
                await self.call(c,"read_capture_manifest",seal,False)
        asyncio.run(run())
