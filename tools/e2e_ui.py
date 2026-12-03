import asyncio, json, subprocess, time, urllib.request, base64, sys
import os; os.makedirs("e2e-shots", exist_ok=True)
import websockets
srv = subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--port","8765"],stdout=open("uv.log","w"),stderr=subprocess.STDOUT)
ch = subprocess.Popen(["google-chrome","--headless=new","--no-sandbox","--disable-gpu","--remote-debugging-port=9333","--window-size=1500,860","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
time.sleep(4)
tabs = json.load(urllib.request.urlopen("http://localhost:9333/json"))
ws_url = [t for t in tabs if t["type"]=="page"][0]["webSocketDebuggerUrl"]
async def main():
    async with websockets.connect(ws_url, max_size=50_000_000) as ws:
        i=[0]
        async def send(m,**p):
            i[0]+=1; await ws.send(json.dumps({"id":i[0],"method":m,"params":p}))
            while True:
                r=json.loads(await ws.recv())
                if r.get("id")==i[0]: return r.get("result",r)
        async def js(e):
            r=await send("Runtime.evaluate",expression=e,returnByValue=True,awaitPromise=True); return r.get("result",{}).get("value")
        async def mouse(t,x,y,**k): await send("Input.dispatchMouseEvent",type=t,x=x,y=y,button="left",buttons=1 if t!="mouseReleased" else 0,clickCount=1,**k)
        async def click(x,y): await mouse("mouseMoved",x,y); await mouse("mousePressed",x,y); await mouse("mouseReleased",x,y); await asyncio.sleep(.5)
        async def center(sel):
            return await js(f"(()=>{{const r=document.querySelector({json.dumps(sel)}).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}})()")
        async def shot(n):
            r=await send("Page.captureScreenshot",format="png"); open(f"./e2e-shots/{n}.png","wb").write(base64.b64decode(r["data"]))
        async def node(name):
            return await js(f"(()=>{{const g=[...document.querySelectorAll('.node')].find(n=>n.textContent.trim()==={json.dumps(name)});const r=g.querySelector('.box').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}})()")
        async def drag(a,b,steps=8):
            await mouse("mouseMoved",*a); await mouse("mousePressed",*a)
            for s in range(1,steps+1): await mouse("mouseMoved",a[0]+(b[0]-a[0])*s/steps,a[1]+(b[1]-a[1])*s/steps)
            await mouse("mouseReleased",*b); await asyncio.sleep(.6)
        await send("Page.enable"); await send("Page.navigate",url="http://localhost:8765/sandbox?s=blank"); await asyncio.sleep(2.5)
        plan=await js("(()=>{const r=document.getElementById('plan').getBoundingClientRect();return [r.x,r.y,r.width,r.height]})()")
        px,py=plan[0],plan[1]
        for kind,(x,y) in (("host",(120,110)),("host",(520,330)),("switch",(330,200)),("host",(700,120))):
            c=await center(f'.pal-i[data-k="{kind}"]'); await drag(c,(px+x,py+y))
        print("devices:",await js("rep.devices.map(d=>d.name+'@'+d.x+','+d.y).join(' ')"))
        # drag PC2 to a new place
        a=await node("PC2"); await drag(a,(a[0]+60,a[1]+40)); print("after move:",await js("rep.devices.map(d=>d.name+'@'+d.x+','+d.y).join(' ')"))
        # cable tool: choose Cat6
        await click(*await center("#bCable")); await click(*await center('.ct[data-t="cat6"]'))
        await click(*await node("PC1")); await shot("e2e-menu-first")
        rows=await js("[...document.querySelectorAll('#menu .pr')].map(r=>r.textContent)"); print("menu:",rows)
        await click(*await center('#menu .pr:not(.dis)'))
        # bend: click empty space twice then device
        await click(px+120,py+300); await click(px+330,py+300)
        await mouse("mouseMoved",px+300,py+240); await shot("e2e-bend-live")
        await click(*await node("SW1")); await shot("e2e-menu-second")
        print("menu2:",await js("[...document.querySelectorAll('#menu .pr')].map(r=>r.textContent)"))
        await click(*await center('#menu .pr:not(.dis)'))
        print("cables:",await js("JSON.stringify(rep.cables.map(c=>({a:c.a,b:c.b,type:c.type,len:c.length_m,bends:c.route.length,ok:c.ok})))"))
        # second cable should reuse cat6 with no prompt
        await click(*await node("PC2")); await click(*await center('#menu .pr:not(.dis)')); await click(*await node("SW1")); await click(*await center('#menu .pr:not(.dis)'))
        print("cables2:",await js("rep.cables.length"), "type still:",await js("cableType"))
        await shot("e2e-final")
asyncio.run(main()); srv.terminate(); ch.terminate()
