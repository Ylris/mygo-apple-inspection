"""Compare offline Edge/WASM inference with saved Python scores. Requires Playwright."""
import argparse
import csv
import functools
import http.server
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

MODEL = Path(__file__).resolve().parent
WEB = MODEL.parent / "web"
ROOT = MODEL.parents[1]


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def verify_quality(page):
    """Check the public entry points, including visual referrals at either table cutoff."""
    expect(page.locator("nav button")).to_have_count(2)
    expect(page.locator("#original-report-tab")).to_have_text("模型与阈值")
    expect(page.locator("#original-report-tab")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("[data-role=scores] tr")).to_have_count(3)
    page.locator("#quality-tab").click()
    expected = {
        "fresh": "初筛通过", "golden": "需复检 · 可见外观缺陷", "rot": "品质差 · 疑似腐烂",
        "bruise": "需复检 · 可见外观缺陷", "scab": "需复检 · 可见外观缺陷",
        "rolling": "需复检 · 可见外观缺陷", "healthy-turn": "初筛通过", "damaged-turn": "需复检 · 可见外观缺陷",
    }
    records = {}
    for key, verdict in expected.items():
        page.locator(f"[data-q-example={key}]").click()
        expect(page.locator("#q-visual")).to_be_visible(timeout=90000)
        expect(page.locator("#q-verdict")).to_have_text(verdict)
        record = {field:page.locator("#q-" + field).text_content()
                  for field in ("width","fraction","lab","ssc","sweetness","crunchiness",
                                "score","rot-score","defect-score","verdict")}
        if key in ("rolling", "healthy-turn", "damaged-turn"):
            expect(page.locator("#q-frame-scores tr")).to_have_count(8)
            record["representative"] = page.locator("#q-representative").text_content()
            record["rot_peak_time"] = page.locator("#q-rot-time").text_content()
            record["defect_peak_time"] = page.locator("#q-defect-time").text_content()
        if key=="golden":
            expect(page.locator("#q-method")).to_contain_text("采用颜色估 SSC")
            page.locator("#q-use-color").uncheck()
            expect(page.locator("#q-method")).to_contain_text("仅用大小")
            page.locator("#q-use-color").check()
            expect(page.locator("#q-score")).to_have_text(record["score"])
        page.locator("#q-threshold").focus()
        page.keyboard.press("Home")
        expect(page.locator("#q-verdict")).to_have_text("推断品质差" if verdict=="初筛通过" else verdict)
        page.keyboard.press("End")
        expect(page.locator("#q-verdict")).to_have_text(verdict)
        page.locator("#q-reset").click()
        records[key] = record
    # Upload identical pixels with a misleading new name to check that only content decides the result.
    page.locator("#q-file").set_input_files({"name":"normal.jpg", "mimeType":"image/jpeg",
                                             "buffer":(WEB/"examples/rot.jpg").read_bytes()})
    expect(page.locator("#q-verdict")).to_have_text(expected["rot"],timeout=90000)
    page.locator("#q-file").set_input_files(str(WEB/"examples/healthy-turn.mp4"))
    expect(page.locator("#q-verdict")).to_have_text(expected["healthy-turn"],timeout=90000)
    expect(page.locator("#q-frame-scores tr")).to_have_count(8)
    page.locator("#q-file").set_input_files({"name":"bad-encoding.mp4", "mimeType":"video/mp4",
                                             "buffer":b"not an encoded video"})
    expect(page.locator("#q-verdict")).to_have_text("需复检 · 取证不足", timeout=90000)
    expect(page.locator("#q-visual")).to_be_hidden()
    return records


def verify(edge, inputs, report):
    rot = list(csv.DictReader((MODEL / "rot_test_predictions.csv").open()))
    defect = {r["path"]: float(r["score"]) for r in csv.DictReader((ROOT / "artifacts/test_predictions.csv").open())}
    rules = json.loads((WEB / "rules.json").read_text())
    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        serve = Path(temp)
        (serve / "app").symlink_to(WEB, target_is_directory=True)
        (serve / "photos").symlink_to(ROOT / "data/images", target_is_directory=True)
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=temp)) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            origin = f"http://127.0.0.1:{server.server_port}"
            browser = playwright.chromium.launch(executable_path=edge, headless=True)
            page = browser.new_page()
            external = []
            def intercept(route):
                url = route.request.url
                if url.startswith((origin + "/", "blob:", "data:")):
                    route.continue_()
                else:
                    external.append(url)
                    route.abort()
            page.route("**/*",intercept)
            page.goto(origin + "/app/")
            sample_results=verify_quality(page)
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            refs = rot if inputs == "all" else rot[:5]
            sample = [{"path":"/photos/"+r["path"].removeprefix("data/images/")} for r in refs]
            actual = page.evaluate("""async samples => {
                const {scores} = await import('./inference.js');
                const results=[];
                for (const row of samples) {
                    const img = new Image(); img.src=row.path; await img.decode(); results.push(await scores(img));
                }
                return results;
            }""",sample)
            browser.close()
            server.shutdown()
            assert not external, f"Attempted external requests: {external}"
    check={}
    for key, threshold in [("rot",rules["rot"]),("defect",rules["photoDefect"])]:
        expected = [float(r["score"]) if key=="rot" else defect[r["path"]] for r in refs]
        deltas = [abs(pred[key]-reference) for pred,reference in zip(actual,expected)]
        disagreements = [refs[i]["path"] for i,(pred,reference) in enumerate(zip(actual,expected))
                         if (pred[key]>=threshold)!=(reference>=threshold)]
        check[key] = {"n":len(refs),"decision_disagreements":disagreements,
                      "max_abs_score_difference":max(deltas),"mean_abs_score_difference":sum(deltas)/len(deltas)}
    summary={"browser":"Chromium (Microsoft Edge)" if edge else "Playwright Chromium","external_requests":external,
             "quality_golden_example":sample_results["golden"], "built_in_samples":sample_results,"retained_photo_comparison":check}
    report.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(check,ensure_ascii=False),flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser", help="Path to Edge or Chromium executable")
    parser.add_argument("--photos",choices=["all","smoke"],default="all")
    parser.add_argument("--report",type=Path,default=MODEL/"browser_verification.json")
    args=parser.parse_args()
    verify(args.browser,args.photos,args.report)
