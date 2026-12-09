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
    """Verify the installed app uses one selected model and cutoff on both pages."""
    expect(page.locator("nav button")).to_have_count(2)
    expect(page.locator("[data-role=model] option")).to_have_count(3)
    page.evaluate((MODEL.parent/"desktop/verify-macos.js").read_text())
    page.locator("#quality-tab").click()
    records = {}
    for key in ("fresh","rot","bruise","scab","rolling","healthy-turn","damaged-turn"):
        page.locator(f"[data-q-example={key}]").click()
        expect(page.locator("#q-visual")).to_be_visible(timeout=90000)
        raw = float(page.locator("#q-score").get_attribute("data-raw"))
        cutoff = float(page.locator("#q-threshold").input_value())
        record = {field:page.locator("#q-" + field).text_content()
                  for field in ("width","fraction","lab","ssc","sweetness","crunchiness","table-score",
                                "score","rot-score","defect-score","verdict")}
        assert (page.locator("#q-result").get_attribute("data-state") == "good") == (raw < cutoff)
        if key in ("rolling", "healthy-turn", "damaged-turn"):
            expect(page.locator("#q-frame-scores tr")).to_have_count(8)
            record["representative"] = page.locator("#q-representative").text_content()
            record["rot_peak_time"] = page.locator("#q-rot-time").text_content()
            record["defect_peak_time"] = page.locator("#q-defect-time").text_content()
        records[key] = record
    # The color-reference image is an uploaded validation fixture.
    fixture = ROOT / "04-整果验证/公开资料/frames/f360-apple-golden-3-r0/r0_223.jpg"
    page.locator("#q-file").set_input_files(str(fixture))
    expect(page.locator("#q-visual")).to_be_visible(timeout=90000)
    color_score = page.locator("#q-score").text_content()
    page.locator("#q-use-color").uncheck()
    expect(page.locator("#q-method")).to_contain_text("仅用大小")
    page.locator("#q-use-color").check()
    expect(page.locator("#q-score")).to_have_text(color_score)
    # Upload identical pixels with a misleading new name to check that only content decides the result.
    page.locator("#q-file").set_input_files({"name":"normal.jpg", "mimeType":"image/jpeg",
                                             "buffer":(WEB/"examples/rot.jpg").read_bytes()})
    expect(page.locator("#q-verdict")).to_have_text(records["rot"]["verdict"],timeout=90000)
    page.locator("#q-file").set_input_files(str(WEB/"examples/healthy-turn.mp4"))
    expect(page.locator("#q-verdict")).to_have_text(records["healthy-turn"]["verdict"],timeout=90000)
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
             "built_in_samples":sample_results,"retained_photo_comparison":check}
    report.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(check,ensure_ascii=False),flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser", help="Path to Edge or Chromium executable")
    parser.add_argument("--photos",choices=["all","smoke"],default="all")
    parser.add_argument("--report",type=Path,default=MODEL/"browser_verification.json")
    args=parser.parse_args()
    verify(args.browser,args.photos,args.report)
