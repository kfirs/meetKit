"""Real Chromium UI journeys. No external network or real media."""
import json, os, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
ARTIFACT=Path(os.environ.get("MEETKIT_UI_OUTPUT","/tmp/meetkit-ui-evidence"))
ARTIFACT.mkdir(parents=True,exist_ok=True)
uri=(ROOT/"index.html").as_uri()
def check_layout(page, name):
    result=page.evaluate("""() => {
      let bad=[];
      for(const b of document.querySelectorAll('button')) {
        if(b.disabled || b.getClientRects().length===0) continue;
        const r=b.getBoundingClientRect();
        if(r.height<47.5 || r.width<47.5 || r.left < -1 || r.right > innerWidth+1) bad.push({text:b.textContent.trim(),rect:[r.left,r.right,r.width,r.height]});
        if(!b.textContent.trim()&&!b.getAttribute('aria-label')) bad.push({unlabeled:true});
      }
      return {overflow:document.documentElement.scrollWidth-innerWidth,bad};
    }""")
    assert result['overflow'] <=1, (name,result)
    assert not result['bad'], (name,result)

def click(page, selector):
    page.locator(selector).click()

def assert_focus_visible(page, selector, label):
    loc=page.locator(selector)
    assert loc.evaluate("(e) => e === document.activeElement"),(label,"keyboard focus",page.evaluate("document.activeElement?.outerHTML"))
    box=loc.bounding_box()
    scroll=page.evaluate("scrollY")
    viewport=page.viewport_size
    assert box and box["y"]>=-1 and box["y"]+box["height"]<=viewport["height"]+1,(label,box,viewport,scroll)

def keyboard_activate(page, selector):
    loc=page.locator(selector)
    loc.scroll_into_view_if_needed()
    loc.focus()
    loc.press("Enter")

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
    receipts=[]
    for width,height,scale,reduced in [(320,640,1,False),(360,800,1,False),(390,844,1,False),(430,932,1,False),(640,400,1,False),(320,640,2,True),(390,844,1.5,True),(430,932,2,True)]:
        context=browser.new_context(viewport={"width":width,"height":height},device_scale_factor=1,reduced_motion="reduce" if reduced else "no-preference")
        page=context.new_page()
        faults=[];external=[]
        page.on("pageerror",lambda err:faults.append(str(err)))
        page.on("request",lambda request:external.append(request.url) if not request.url.startswith("file:") else None)
        page.goto(uri,wait_until="load")
        if scale>1: page.evaluate("(scale)=>document.documentElement.style.fontSize=(scale*100)+'%'",scale)
        tag=f"{width}x{height}-{scale:g}x"+("-reduce" if reduced else "")
        assert page.get_by_text("DEMO · fictional",exact=False).is_visible()
        check_layout(page,tag+" home")
        if width==390 and scale==1:page.screenshot(path=str(ARTIFACT/"home.png"),full_page=True)
        click(page,"[data-action=consent]")
        assert page.locator("[data-action=start]").is_disabled()
        page.locator("#consent").check()
        keyboard_activate(page,"[data-action=start]")
        assert_focus_visible(page,"#heading",tag+" start focus")
        assert page.get_by_text("SIMULATED RECORDING",exact=True).is_visible()
        check_layout(page,tag+" capture")
        keyboard_activate(page,'.moment[data-peek="photo-1"]')
        assert_focus_visible(page,'.moment[data-peek="photo-1"]',tag+" list remains focused (not orbit)")
        if reduced: assert page.locator(".wave-bar").first.evaluate("(e)=>getComputedStyle(e).animationName")=="none"
        if width==390 and scale==1:page.screenshot(path=str(ARTIFACT/"capture.png"),full_page=True)
        click(page,"[data-action=pause]")
        initial=page.locator("#timer").inner_text()
        page.wait_for_timeout(1100)
        assert page.locator("#timer").inner_text()==initial,tag
        assert page.get_by_text("PAUSED SAMPLE · NO MIC",exact=True).is_visible()
        click(page,"[data-action=note]")
        page.locator("#note").fill('<img src=x onerror="alert(1)"> fictional sample')
        click(page,"[data-action=photo]")
        assert page.locator("#note").input_value().startswith("<img"),tag
        click(page,"[data-action=finish]")
        assert page.locator("#note").evaluate("(e) => e === document.activeElement"),tag
        click(page,"[data-action=save-note]")
        assert page.get_by_text('<img src=x onerror="alert(1)"> fictional sample',exact=False).is_visible()
        assert page.locator("img[src=x]").count()==0
        check_layout(page,tag+" paused")
        click(page,"[data-action=resume]")
        click(page,"[data-action=mark]")
        keyboard_activate(page,"[data-action=finish]")
        assert_focus_visible(page,"#heading",tag+" finish-to-replay focus")
        assert page.get_by_text("Sample report ready · fixture only").is_visible()
        check_layout(page,tag+" replay")
        if width==390 and scale==1:page.screenshot(path=str(ARTIFACT/"replay.png"),full_page=True)
        click(page,"[data-select=demo-1]")
        assert page.get_by_text("Captured during a sample break. No linked audio.").is_visible()
        assert page.locator("#seek").count()==0
        click(page,"[data-select=photo-1]")
        click(page,"[data-action=play]")
        assert "Pause" in page.locator("[data-action=play]").inner_text()
        click(page,"[data-action=play]")
        # Simulate the last one second of a silent preview. The auto-end must
        # not replace the focused control or unexpectedly change the viewport.
        slider=page.locator("#seek")
        slider.focus()
        slider.press("End")
        slider.press("ArrowLeft")
        keyboard_activate(page,"[data-action=play]")
        page.wait_for_timeout(1500)
        assert "Preview" in page.locator("[data-action=play]").inner_text(),tag
        assert_focus_visible(page,"[data-action=play]",tag+" silent auto-end focus")
        click(page,"[data-action=back15]")
        click(page,"[data-action=back15]")
        assert page.locator("#seek").input_value()=="1127000"
        keyboard_activate(page,"[data-action=action]")
        assert_focus_visible(page,"#heading",tag+" replay-to-action focus")
        check_layout(page,tag+" action")
        if width==390 and scale==1:page.screenshot(path=str(ARTIFACT/"action.png"),full_page=True)
        click(page,"[data-evidence=note-2]")
        assert page.get_by_text("Validate the flow before adding more features.",exact=False).is_visible()
        click(page,"[data-view=action]")
        click(page,"[data-action=review]")
        page.locator("#draft-title").fill("Edited fictional draft")
        click(page,"[data-view=replay]")
        click(page,"[data-view=action]")
        assert page.locator("#draft-title").input_value()=="Edited fictional draft"
        click(page,"[data-action=save-draft]")
        assert page.get_by_text("Reviewed sample draft saved in memory only. Nothing sent.").is_visible()
        assert page.get_by_text("Needs owner").is_visible()
        assert page.get_by_text("No deadline specified").is_visible()
        click(page,"[data-action=dismiss]")
        assert page.get_by_text("Sample draft dismissed locally. Nothing sent.").is_visible()
        click(page,"[data-action=home]")
        click(page,"[data-action=reset]")
        assert page.get_by_text("Try a sample meeting").is_visible()
        assert not external,(tag,external)
        assert not faults,(tag,faults)
        receipts.append({"scenario":tag,"status":"pass","device":"headless Chromium","external_requests":len(external),"page_errors":len(faults)})
        context.close()
        print("PASS",tag,flush=True)
    browser.close()
    (ARTIFACT/"ui-receipt.json").write_text(json.dumps(receipts,indent=2)+"\n")
