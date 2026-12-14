"""Run with Playwright installed. The first argument is the analysis Python."""
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile



def exercise(url):
    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width":1400,"height":920})
        errors = []
        page.on("pageerror",lambda exc: errors.append(str(exc)))
        assert page.request.get(url.split("/",3)[0]+"//"+url.split("/")[2]+"/").status == 404
        assert page.request.post(url+"state",data={}).status == 403
        page.goto(url)
        expect(page.locator("#pts")).to_contain_text("原始 PTS")
        expect(page.locator("#colorInfo")).to_contain_text("PNG")
        page.locator("#zoom").click()
        assert page.locator("#view").bounding_box()["width"]==1920
        page.locator("#zoom").click()
        page.locator("#viewMode").click()
        expect(page.locator("#colorInfo")).to_contain_text("辨識用")
        page.locator("#viewMode").click()
        expect(page.locator("#colorInfo")).to_contain_text("標準預覽")
        page.locator("#frame").fill("10")
        page.locator("#frame").press("Enter")
        expect(page.locator("#slider")).to_have_value("10")
        box = page.locator("#view").bounding_box()

        def point(x,y):
            return box["x"]+(x+.5)*box["width"]/1920, box["y"]+(y+.5)*box["height"]/1080

        def drag(x,y,u,v):
            page.mouse.move(*point(x,y))
            page.mouse.down()
            page.mouse.move(*point(u,v),steps=4)
            page.mouse.up()

        drag(480,470,489,470)
        expect(page.locator("#colorText")).to_contain_text("HSV")
        for xy in ((410,480),(1460,480),(1700,820),(220,820)):
            page.mouse.click(*point(*xy))
        page.locator('[data-mode="roi"]').click()
        drag(80,40,1860,990)
        page.locator('[data-mode="exclude"]').click()
        drag(200,100,1750,300)
        page.locator("#start").click()
        expect(page.locator("#busy")).to_be_visible()
        expect(page.locator("#nav")).to_be_hidden()
        expect(page.locator("#detail")).to_contain_text("尚未搜尋橘球")
        expect(page.locator("#stamp")).to_contain_text("校正畫面")
        expect(page.locator("#stamp")).to_contain_text("分析快照",timeout=30000)
        expect(page.locator("#step")).to_have_text("逐格搜尋橘球")
        expect(page.locator("#liveStatus")).to_contain_text("候選")
        expect(page.locator("#title")).to_have_text("逐格核對通過",timeout=45000)
        expect(page.locator("#stat")).to_contain_text("觀測")
        page.locator("#frame").fill("18")
        page.locator("#frame").press("Enter")
        expect(page.locator("#stat")).to_contain_text("推估")
        page.locator("#jump").click()
        expect(page.locator("#slider")).to_have_value("2")
        page.locator("#next").click()
        expect(page.locator("#slider")).to_have_value("3")
        page.locator("#overlay").uncheck()
        page.set_viewport_size({"width":390,"height":820})
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.locator("#reset").click()
        expect(page.locator("#setup")).to_be_visible()
        page.wait_for_load_state("networkidle")
        assert not errors,errors
        browser.close()
        print("PASS: local access, sample, geometry, analysis, seek, overlay, mobile width, reset")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        movie = str(Path(folder)/"synthetic.mov")
        wd = Path(__file__).resolve().parent
        subprocess.run([sys.argv[1],"-B","-c","from test_ball import clip;import sys;clip(sys.argv[1],144)",movie],
                       cwd=wd,check=True)
        proc = subprocess.Popen([sys.argv[1],"-B","studio.py",movie,"--no-browser","--reports",folder],
                                cwd=wd,text=True,stdout=subprocess.PIPE)
        try:
            url = next(line.strip() for line in proc.stdout if line.startswith("http://"))
            exercise(url)
        finally:
            proc.send_signal(signal.SIGINT)
            proc.wait(timeout=30)
