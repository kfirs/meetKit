"""Verify the downloadable single-file demo, capture clean user-facing images."""
import json, os, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
output=Path(os.environ.get("MEETKIT_UI_OUTPUT","/tmp/meetkit-ui-evidence"))
output.mkdir(parents=True,exist_ok=True)
bundle=output/"MeetKit-Living-Meeting-demo.html"
subprocess.run([sys.executable,str(root/"build-demo.py"),str(bundle)],check=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
    page=browser.new_page(viewport={"width":390,"height":844},device_scale_factor=1,reduced_motion="reduce")
    errors=[];external=[];security=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.on("request",lambda request:external.append(request.url) if not request.url.startswith(("file:","data:")) else None)
    page.on("console",lambda message:security.append(message.text) if "Content Security Policy" in message.text else None)
    page.goto(bundle.as_uri(),wait_until="load")
    assert page.get_by_text("New sample meeting",exact=True).is_visible()
    page.screenshot(path=str(output/"meetings-clean.png"),full_page=True)
    page.locator('[data-meeting="sample-feedback"]').click()
    page.locator("#handoff-panel [data-action=action]").click()
    assert page.get_by_text("Review customer feedback themes",exact=True).is_visible()
    page.locator("[data-action=home]").click()
    page.locator("[data-action=settings]").click()
    page.locator('[data-add-agent="dot-demo"]').click()
    page.locator("#default-agent").select_option("dot-demo")
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"settings-clean.png"),full_page=True)
    page.locator("[data-action=home]").click()
    page.locator("[data-action=agent-request]").click()
    assert page.locator("[data-action=start]").is_disabled()
    assert not page.locator("#auto-handoff").is_checked()
    page.locator("#auto-handoff").check()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"consent-clean.png"),full_page=True)
    page.locator("#consent").check()
    page.locator("[data-action=start]").click()
    page.locator(".ring-svg").wait_for()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"capture-clean.png"),full_page=True)
    page.locator("[data-action=finish]").click()
    page.locator(".image").wait_for()
    assert page.locator(".image").evaluate("(img)=>img.complete && img.naturalWidth>0")
    assert page.locator("#handoff-stage").inner_text()=="Handoff requested · simulated"
    assert page.locator("[data-action=open-handoff]").count()==0
    assert "Review Assistant (sample agent)" in page.locator("#handoff-panel").inner_text()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"replay-clean.png"),full_page=True)
    timeline=page.locator('[data-select="photo-1"]')
    timeline.scroll_into_view_if_needed()
    timeline.focus()
    for status in ["Accepted · simulated","Agent reviewing · simulated","Sample insights returned"]:
        page.locator("#handoff-stage").filter(has_text=status).wait_for()
    assert timeline.evaluate("(e)=>e===document.activeElement"),"Async returning insights lost timeline keyboard focus"
    box=timeline.bounding_box();assert box["y"]>=-1 and box["y"]+box["height"]<=844+1,box
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"insights-ready-clean.png"),full_page=True)
    page.locator("#handoff-panel [data-action=action]").click()
    assert page.get_by_text("Validate onboarding flow",exact=True).is_visible()
    assert page.get_by_text("Suggested next steps",exact=True).is_visible()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"action-clean.png"),full_page=True)
    # Clean user-initiated manual path screenshots: the exact CTA the owner
    # requested, visible destination and report-scope confirmation.
    page.locator("[data-action=home]").click()
    page.locator("[data-action=consent]").click()
    assert not page.locator("#auto-handoff").is_checked()
    page.locator("#consent").check()
    page.locator("[data-action=start]").click()
    page.locator("[data-action=finish]").click()
    page.locator("#handoff-stage").filter(has_text="Capture ready · local only").wait_for()
    assert page.locator("[data-action=open-handoff]").inner_text()=="Send to agent"
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"manual-ready-clean.png"),full_page=True)
    page.locator("[data-action=open-handoff]").click()
    assert page.locator("#manual-agent").input_value()=="dot-demo"
    assert page.locator("[data-action=confirm-handoff]").is_disabled()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"manual-scope-clean.png"),full_page=True)
    page.locator("#scope-confirm").check()
    page.locator("[data-action=confirm-handoff]").click()
    # The second review can complete while another, already reviewed meeting
    # is selected. Its result must never overwrite the selected meeting.
    page.locator("#home-button").click()
    page.locator('[data-meeting="sample-feedback"]').click()
    page.locator("#handoff-panel [data-action=action]").click()
    assert page.get_by_text("Review customer feedback themes",exact=True).is_visible()
    page.wait_for_timeout(3600)
    assert page.get_by_text("Review customer feedback themes",exact=True).is_visible()
    assert page.get_by_text("Validate onboarding flow",exact=True).count()==0
    page.locator("[data-action=home]").click()
    page.locator('[data-meeting="meeting-2"]').filter(has_text="Insights returned").wait_for()
    page.locator('[data-meeting="meeting-2"]').click()
    page.locator("#handoff-stage").filter(has_text="Sample insights returned").wait_for()
    assert page.locator("[data-action=open-handoff]").count()==0
    page.locator("#handoff-panel [data-action=action]").click()
    page.locator("#followup").fill("What should we validate first?")
    page.locator("[data-action=add-followup]").click()
    assert page.get_by_text("What should we validate first?",exact=True).is_visible()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"history-insights-clean.png"),full_page=True)
    page.locator("[data-action=home]").click()
    page.locator('[data-meeting="meeting-2"]').click()
    page.locator("#handoff-panel [data-action=action]").click()
    assert page.get_by_text("What should we validate first?",exact=True).is_visible()
    # Generate two local samples, then an opted-in pending sample. With eight
    # archive entries the Show more control exists; async status updates must
    # retain focus instead of sending keyboard traversal to document body.
    for auto in [False,False,True]:
        page.locator("#home-button").click()
        page.locator("[data-action=consent]").click()
        page.locator("#consent").check()
        if auto:page.locator("#auto-handoff").check()
        page.locator("[data-action=start]").click()
        page.locator("[data-action=finish]").click()
        page.get_by_text("Sample capture ready · fixture only",exact=True).wait_for()
    page.locator("#home-button").click()
    more=page.locator('[data-action="more-history"]')
    more.scroll_into_view_if_needed()
    more.focus()
    page.locator('[data-meeting="meeting-5"]').filter(has_text="Insights returned").wait_for()
    assert more.evaluate("(e)=>e===document.activeElement"),"Async previous-meeting status lost Show more focus"
    box=more.bounding_box();assert box["y"]>=-1 and box["y"]+box["height"]<=844+1,box
    more.press("Enter")
    assert page.locator(".meeting-card").count()==8
    assert page.locator('[data-action="more-history"]').count()==0
    assert page.locator(".meeting-card").last.evaluate("(e)=>e===document.activeElement"),"Show more did not focus newly revealed list"
    assert not errors,errors
    assert not external,external
    assert not security,security
    (output/"bundle-receipt.json").write_text(json.dumps({"status":"pass","browser":browser.version,"viewport":"390x844","reduced_motion":True,"page_errors":len(errors),"external_requests":len(external),"csp_violations":len(security)},indent=2)+"\n")
    browser.close()
print("PASS standalone downloadable HTML bundle, no external requests, page errors or CSP violations")
