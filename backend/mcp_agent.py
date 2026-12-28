"""Read-only MCP adapter. Configure a meeting-scoped reader token in the caller's secret store."""
import json, os, urllib.request
from urllib.parse import urlparse
from uuid import UUID
from mcp.server.fastmcp import FastMCP, Image
mcp=FastMCP("inPersonMeetKit")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
OPENER=urllib.request.build_opener(NoRedirect())
def read(path,max_bytes=12*1024*1024):
    base=os.environ["MEETKIT_API_URL"].rstrip("/")
    u=urlparse(base)
    if u.scheme!="https" and not (u.scheme=="http" and u.hostname in {"127.0.0.1","localhost","::1"}):
        raise ValueError("Use HTTPS for hosted API")
    if u.username or u.password or u.query or u.fragment:
        raise ValueError("Invalid API URL")
    req=urllib.request.Request(base+path,headers={"Authorization":"Bearer "+os.environ["MEETKIT_READER_TOKEN"]})
    with OPENER.open(req,timeout=30) as resp:
        content=resp.read(max_bytes+1)
        if len(content)>max_bytes: raise ValueError("Result too large; select smaller artifact or use authorized streaming API")
        return resp.headers.get_content_type(),content

@mcp.tool()
def get_meeting(meeting_id:str)->dict:
    """Get a consented meeting manifest, timestamps, available items and processing status."""
    return json.loads(read(f"/v1/meetings/{UUID(meeting_id)}")[1])
@mcp.tool()
def get_report(meeting_id:str)->dict:
    """Get the meeting report with transcript, summary, decisions, actions and media references."""
    return json.loads(read(f"/v1/meetings/{UUID(meeting_id)}/report")[1])
@mcp.tool()
def get_photo(meeting_id:str,item_id:str)->Image:
    """Read one selected image for this meeting. Does not pull audio or unrelated files."""
    mid,iid=UUID(meeting_id),UUID(item_id)
    manifest=get_meeting(str(mid))["manifest"]
    if not any(i["id"]==str(iid) and i["kind"]=="photo" for i in manifest["items"]):
        raise ValueError("Item is not a photo")
    typ,body=read(f"/v1/meetings/{mid}/items/{iid}",8*1024*1024)
    if typ not in {"image/jpeg","image/png","image/webp"}: raise ValueError("Item is not an image")
    return Image(data=body,format=typ.split("/")[1])

if __name__=="__main__": mcp.run()
