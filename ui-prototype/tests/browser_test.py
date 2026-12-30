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
      for(const b of document.querySelectorAll('button,select')) {
        if(b.disabled || b.getClientRects().length===0) continue;
        const r=b.getBoundingClientRect();
        if(r.height<47.5 || r.width<47.5 || r.left < -1 || r.right > innerWidth+1) bad.push({text:b.textContent.trim(),rect:[r.left,r.right,r.width,r.height]});
        if(b.tagName==='BUTTON'&&!b.textContent.trim()&&!b.getAttribute('aria-label')) bad.push({unlabeled:true});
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
        assert page.locator(".meeting-card").count()==3
        page.locator("#history-search").fill("Sprint planning")
        assert page.locator(".meeting-card").count()==1
        keyboard_activate(page,'[data-meeting="sample-planning"]')
        assert page.get_by_text("Sprint planning",exact=True).is_visible()
        assert page.locator("#handoff-stage").inner_text()=="Capture ready · local only"
        click(page,"[data-view=action]")
        assert page.get_by_text("No returned insights yet.",exact=True).is_visible()
        assert page.locator(".draft-card").count()==0
        click(page,"[data-action=home]")
        page.locator("#history-search").fill("No matching sample")
        assert page.get_by_text("No matching fictional meetings. Try another search.",exact=True).is_visible()
        page.locator("#history-search").fill("")
        click(page,'[data-meeting="sample-feedback"]')
        click(page,"#handoff-panel [data-action=action]")
        assert page.get_by_text("Review customer feedback themes",exact=True).is_visible()
        assert page.get_by_text("Validate onboarding flow",exact=True).count()==0
        click(page,"[data-action=home]")
        if width==390 and scale==1:page.screenshot(path=str(ARTIFACT/"home.png"),full_page=True)
        click(page,"[data-action=settings]")
        assert page.locator("#default-agent").input_value()=="review-demo"
        click(page,'[data-add-agent="dot-demo"]')
        page.locator("#default-agent").select_option("dot-demo")
        assert_focus_visible(page,"#default-agent",tag+" default selection focus")
        check_layout(page,tag+" settings")
        click(page,"[data-action=home]")
        click(page,"[data-action=consent]")
        assert not page.locator("#auto-handoff").is_checked()
        assert page.get_by_text("Local only · automatic handoff off.",exact=True).is_visible()
        check_layout(page,tag+" consent")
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
        page.get_by_text("Sample capture ready · fixture only",exact=True).wait_for()
        assert page.locator("#handoff-stage").inner_text()=="Capture ready · local only"
        assert page.locator("[data-action=open-handoff]").inner_text()=="Send to agent"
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
        # Local reports stay local until explicit configured agent selection and
        # report-scope confirmation, with cancellation and recipient changes safe.
        keyboard_activate(page,"[data-action=open-handoff]")
        assert_focus_visible(page,"#heading",tag+" handoff heading")
        check_layout(page,tag+" manual handoff")
        assert page.locator("#manual-agent").input_value()=="dot-demo"
        assert page.locator("[data-action=confirm-handoff]").is_disabled()
        click(page,"[data-action=cancel-handoff]")
        assert page.locator("#handoff-stage").inner_text()=="Capture ready · local only"
        click(page,"[data-action=open-handoff]")
        page.locator("#scope-confirm").check()
        page.locator("#manual-agent").select_option("review-demo")
        assert not page.locator("#scope-confirm").is_checked()
        assert page.locator("[data-action=confirm-handoff]").is_disabled()
        page.locator("#scope-confirm").check()
        keyboard_activate(page,"[data-action=confirm-handoff]")
        assert_focus_visible(page,"#handoff-title",tag+" requested feedback focus")
        for status in ["Handoff requested · simulated","Accepted · simulated","Agent reviewing · simulated","Sample insights returned"]:
            page.locator("#handoff-stage").filter(has_text=status).wait_for()
        assert page.locator("[data-action=open-handoff]").count()==0
        assert page.locator("#handoff-title").evaluate("(e)=>e===document.activeElement"),tag+" progress retained focus"
        keyboard_activate(page,"#handoff-panel [data-action=action]")
        assert_focus_visible(page,"#heading",tag+" replay-to-action focus")
        assert page.get_by_text("Suggested next steps",exact=True).is_visible()
        check_layout(page,tag+" action")
        if width==390 and scale==1:page.screenshot(path=str(ARTIFACT/"action.png"),full_page=True)
        page.locator("[data-evidence=note-2]").first.click()
        assert page.get_by_text("Validate the flow before adding more features.",exact=False).is_visible()
        click(page,"[data-view=action]")
        click(page,"[data-action=review]")
        page.locator("#draft-title").fill("Edited fictional draft")
        click(page,"[data-view=replay]")
        click(page,"[data-view=action]")
        assert page.locator("#draft-title").input_value()=="Edited fictional draft"
        click(page,"[data-action=save-draft]")
        assert page.get_by_text("Reviewed sample draft saved with this meeting. Nothing sent.").is_visible()
        assert page.get_by_text("Needs owner").is_visible()
        assert page.get_by_text("No deadline specified").is_visible()
        page.locator("#followup").fill("What should the fictional agent check?")
        click(page,"[data-action=add-followup]")
        assert page.get_by_text("What should the fictional agent check?",exact=True).is_visible()
        click(page,"[data-action=dismiss]")
        assert page.get_by_text("Sample draft dismissed locally. Nothing sent.").is_visible()
        click(page,"[data-action=home]")
        assert page.get_by_text("New sample meeting",exact=True).is_visible()
        click(page,'[data-meeting="meeting-1"]')
        click(page,"#handoff-panel [data-action=action]")
        assert page.get_by_text("Edited fictional draft",exact=True).is_visible()
        assert page.get_by_text("What should the fictional agent check?",exact=True).is_visible()
        assert page.get_by_text("Sample draft dismissed locally. Nothing sent.",exact=True).is_visible()
        click(page,"[data-action=home]")
        click(page,'[data-meeting="sample-feedback"]')
        click(page,"#handoff-panel [data-action=action]")
        assert page.get_by_text("Review customer feedback themes",exact=True).is_visible()
        assert page.get_by_text("What should the fictional agent check?",exact=True).count()==0
        click(page,"[data-action=home]")
        click(page,"[data-action=settings]")
        assert page.locator("#default-agent").input_value()=="dot-demo",tag+" settings retained"
        click(page,"[data-action=home]")
        if width==320 and scale==2:
            # Configured default is Dot, simulated initiating agent is the other
            # configured agent. Recording and automatic handoff still require
            # per-meeting consent; manual return is pinned and not retargetable.
            click(page,"[data-action=agent-request]")
            assert page.get_by_text("Sample request from",exact=False).is_visible()
            assert not page.locator("#auto-handoff").is_checked()
            assert page.locator("[data-action=start]").is_disabled()
            page.locator("#consent").check()
            click(page,"[data-action=start]")
            click(page,"[data-action=finish]")
            page.get_by_text("Sample capture ready · fixture only",exact=True).wait_for()
            assert page.locator("[data-action=open-handoff]").inner_text()=="Send back to agent"
            click(page,"[data-action=open-handoff]")
            assert page.locator("#manual-agent").input_value()=="review-demo"
            assert page.locator("#manual-agent").is_disabled()
            page.locator("#scope-confirm").check()
            click(page,"[data-action=confirm-handoff]")
            page.locator("#handoff-stage").filter(has_text="Sample insights returned").wait_for()
            assert page.locator("[data-action=open-handoff]").count()==0

        assert not external,(tag,external)
        assert not faults,(tag,faults)
        receipts.append({"scenario":tag,"status":"pass","device":"headless Chromium","external_requests":len(external),"page_errors":len(faults)})
        context.close()
        print("PASS",tag,flush=True)
    browser.close()
    (ARTIFACT/"ui-receipt.json").write_text(json.dumps(receipts,indent=2)+"\n")
