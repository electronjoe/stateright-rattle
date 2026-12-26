#!/usr/bin/env python3
"""Optional end-to-end UI tests. Requires Playwright for Python and Chromium.

Build examples/increment and examples/timers with tools/build.py before running.
"""

from contextlib import contextmanager
from pathlib import Path
import json
import os
import subprocess

from playwright.sync_api import sync_playwright, expect


@contextmanager
def serving(*args):
    binary = Path(__file__).resolve().parents[2] / "bin" / args[0]
    with subprocess.Popen([binary, *args[1:]], stdout=subprocess.PIPE, text=True) as server:
        try:
            url = server.stdout.readline().strip().split()[-1]
            assert url.startswith("http://127.0.0.1:")
            yield url
        finally:
            server.terminate()


def navigate(page, url):
    page.goto(url)
    expect(page.locator("#status")).to_have_text("Conclusive")
    page.get_by_role("link", name="Counterexample").click()
    expect(page.locator("#local")).to_contain_text("Violated")
    expect(page.locator("#path li")).to_have_count(6)
    page.keyboard.press("k")
    expect(page.locator("#local")).to_contain_text("Unknown")
    page.keyboard.press("ArrowDown")
    expect(page.locator("#local")).to_contain_text("Violated")
    page.get_by_role("link", name="Init 0").click()
    page.get_by_role("link", name="Read(0)").last.click()
    expect(page.locator("#path li")).to_have_count(3)
    page.locator("#compact").check()
    expect(page.locator("#state")).to_have_class("compact")
    page.goto(url + "#/steps/99")
    expect(page.locator("#error")).to_contain_text("No such action")
    page.goto(url + "#/steps/0")
    expect(page.locator("#error")).to_be_hidden()


def trace(page):
    page.locator("summary").click()
    upload = page.locator("#trace-file")
    sample = {"schema": "stateright.trace/1", "start": "<b>0</b>", "prefix": ["A"], "cycle": ["B"]}
    upload.set_input_files({"name": "trace.json", "mimeType": "application/json",
                            "buffer": json.dumps(sample).encode()})
    expect(page.locator("#trace-prefix")).to_have_text("Prefix\n<b>0</b>\nA")
    expect(page.locator("#trace-prefix b")).to_have_count(0)
    expect(page.locator("#trace-cycle")).to_have_text("Repeat forever\nB")
    upload.set_input_files({"name": "bad.json", "mimeType": "application/json", "buffer": b"{}"})
    expect(page.locator("#trace-prefix")).to_have_text("Invalid temporal trace")
    expect(page.locator("#trace-cycle")).to_be_empty()


def cycles(page, url):
    # The same cases as Stateright-TL's ui/cycle-steps.test.html, with a live path list.
    for loop, expected in [(0, "Cycle starts at step 2"), (1, "Cycle starts at step 3"), (None, "")]:
        spec = {"name": "goal", "verdict": "Violated", "path": "0/0", "loopStart": loop}
        report = {"model": "Test", "check": {"status": "Conclusive", "states": 2, "unique": 2,
                  "depth": 2, "running": False, "properties": [spec]}}
        page.route("**/.status", lambda route: route.fulfill(json=report))
        page.goto(url + "#/steps/0/0")
        page.reload()
        expect(page.locator("#path li")).to_have_count(3)
        expect(page.locator("#discoveries")).to_contain_text("goal")
        label = page.locator("#discoveries small")
        if loop is not None:
            expect(label).to_have_text(expected)
            expect(page.locator("#path li").nth(loop + 1)).to_have_text(["Init 0", "Read(0)"][loop])
        else:
            expect(label).to_have_count(0)
        page.unroute("**/.status")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        with serving("increment", "explore", "2", "127.0.0.1:0") as url:
            navigate(page, url)
            trace(page)
            cycles(page, url)
        with serving("timers", "explore", "127.0.0.1:0", "unordered_nonduplicating", "3") as url:
            page.goto(url + "#/steps/0")
            expect(page.locator("#diagram img")).to_be_visible()
            page.wait_for_function("document.querySelector('#diagram img').naturalWidth > 0")
            page.locator("#choices a").first.click()
            expect(page.locator("#state")).to_contain_text("OUT:")
            page.locator("#complete").check()
            expect(page.locator("#state")).to_contain_text("actor_states")
        assert not errors, errors
        browser.close()
    print("Explorer browser tests passed")


if __name__ == "__main__":
    main()
