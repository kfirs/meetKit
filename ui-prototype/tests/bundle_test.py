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
    assert page.get_by_text("Try a sample meeting",exact=True).is_visible()
    page.locator("[data-action=consent]").click()
    page.locator("#consent").check()
    page.locator("[data-action=start]").click()
    page.locator(".ring-svg").wait_for()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"capture-clean.png"),full_page=True)
    page.locator("[data-action=finish]").click()
    assert page.locator(".image").evaluate("(img)=>img.complete && img.naturalWidth>0")
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"replay-clean.png"),full_page=True)
    page.locator("[data-action=action]").click()
    assert page.get_by_text("Validate onboarding flow",exact=True).is_visible()
    page.evaluate("document.activeElement.blur()")
    page.screenshot(path=str(output/"action-clean.png"),full_page=True)
    assert not errors,errors
    assert not external,external
    assert not security,security
    (output/"bundle-receipt.json").write_text(json.dumps({"status":"pass","browser":browser.version,"viewport":"390x844","reduced_motion":True,"page_errors":len(errors),"external_requests":len(external),"csp_violations":len(security)},indent=2)+"\n")
    browser.close()
print("PASS standalone downloadable HTML bundle, no external requests, page errors or CSP violations")
