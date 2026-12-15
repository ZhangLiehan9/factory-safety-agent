import site, sys, asyncio, contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/".deps"))
site.addsitedir(sys.path[0])
import os
if os.getenv("W2_DEPS"): site.addsitedir(os.environ["W2_DEPS"])
from mcp.server.fastmcp import FastMCP
from app import app, sessions, save
import uvicorn

mcp=FastMCP("workshop-d6",stateless_http=True,json_response=True)

@mcp.tool()
def get_session_observation_d6(session_id:str)->dict:
    """Read latest aligned D6 observation, D5 evidence, rule, work order and pending checks."""
    result=sessions.get(session_id,{"status":"not_found"})
    save({"tool":"get_session_observation_d6","session_id":session_id,"turn":result.get("turn")})
    return result

@contextlib.asynccontextmanager
async def lifespan(application):
    async with mcp.session_manager.run():
        yield

app.router.lifespan_context=lifespan
app.mount("/",mcp.streamable_http_app())
if __name__=="__main__":
    uvicorn.run(app,host="127.0.0.1",port=18088)

