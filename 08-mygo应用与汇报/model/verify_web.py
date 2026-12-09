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
    """Check the opening workflow, including color support and the independent Bad cutoff."""
    expect(page.locator("#quality-tab")).to_have_attribute("aria-pressed", "true")
    page.locator("#q-run").click()
    expect(page.locator("#q-method")).to_contain_text("采用颜色估 SSC")
    result = {field:page.locator("#q-" + field).inner_text()
              for field in ("width","fraction","lab","ssc","sweetness","crunchiness","score","verdict")}
    page.locator("#q-use-color").uncheck()
    expect(page.locator("#q-method")).to_contain_text("仅用大小")
    page.locator("#q-use-color").check()
    expect(page.locator("#q-score")).to_have_text(result["score"])
    page.locator("#q-threshold").focus()
    page.keyboard.press("Home")
    expect(page.locator("#q-verdict")).to_have_text("推断品质差")
    page.keyboard.press("End")
    expect(page.locator("#q-verdict")).to_have_text("推断品质好")
    page.locator("#q-reset").click()
    page.locator("#q-file").set_input_files(str(WEB/"examples/fresh.jpg"))
    page.locator("#q-run").click()
    expect(page.locator("#q-ssc")).to_have_text("色度超出参考范围")
    return result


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
            quality_sample=verify_quality(page)
            page.locator("#inspect-tab").click()
            sample_results={}
            for key, kind in [("fresh","未见明显腐烂"),("rot","疑似烂果"),("bruise","未见明显腐烂"),("rolling","未见明显腐烂")]:
                page.locator(f"[data-sample={key}]").click()
                expect(page.locator("#run")).to_be_enabled(timeout=120000)
                expect(page.locator("#verdict")).to_have_text(kind)
                expect(page.locator("#numbers")).to_be_visible()
                sample_results[key] = {"displayed_risk_out_of_100":page.locator("#risk-value").inner_text(),
                                       "displayed_defect_out_of_100":page.locator("#defect-score").inner_text(),
                                       "verdict":kind,"note":page.locator("#message").inner_text()}
            page.locator("#file").set_input_files(str(WEB/"examples/rot.jpg"))
            page.locator("#run").click()
            expect(page.locator("#verdict")).to_have_text("疑似烂果",timeout=90000)
            page.locator("#file").set_input_files(str(WEB/"examples/rolling.mp4"))
            page.locator("#run").click()
            expect(page.locator("#details")).to_contain_text("8 个视角",timeout=90000)
            page.locator("#report-tab").click()
            expect(page.locator("#matrix")).to_contain_text("777")
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            threshold = page.locator("#report-threshold")
            threshold.focus()
            page.keyboard.press("Home")
            expect(page.locator("#fp")).to_have_text("627")
            expect(page.locator("#tp")).to_have_text("150")
            page.keyboard.press("End")
            expect(page.locator("#fn")).to_have_text("150")
            expect(page.locator("#tn")).to_have_text("627")
            page.locator("#report-reset").click()
            expect(page.locator("#fp")).to_have_text("0")
            expect(page.locator("#inspect-cutoff")).to_have_text("78.2")
            expect(page.locator("#auc")).to_have_text("1.000")
            expect(page.locator("#frame-scores tr")).to_have_count(8)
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
             "quality_golden_example":quality_sample, "built_in_samples":sample_results,"retained_photo_comparison":check}
    report.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(check,ensure_ascii=False),flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser", help="Path to Edge or Chromium executable")
    parser.add_argument("--photos",choices=["all","smoke"],default="all")
    parser.add_argument("--report",type=Path,default=MODEL/"browser_verification.json")
    args=parser.parse_args()
    verify(args.browser,args.photos,args.report)
