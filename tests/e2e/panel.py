"""Open NodeSnitch's tab in a real ComfyUI with a real browser, and use it as a person would.

    python tests/e2e/panel.py PATH_TO_COMFYUI [FOLDER_FOR_THE_PICTURES]

It needs Playwright and its Firefox: `playwright install firefox`.
"""

import os
import pathlib
import re
import sys
import tempfile

import run
from playwright.sync_api import expect, sync_playwright

LOOK = [
    "Loaded a model file that runs code: style.pt",
    "Opened your browser passwords",
    "Ran pip to install nodesnitch-does-not-exist",
]


class Panel:
    def __init__(self, browser, port, theme="dark"):
        self.page = browser.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=2)
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(f"http://127.0.0.1:{port}/")
        self.tab = self.page.locator(".side-bar-button:has(.nodesnitch-icon)")
        self.tab.wait_for(timeout=40_000)
        self.page.evaluate("name => app.extensionManager.setting.set('Comfy.ColorPalette', name)", theme)
        # The news of ComfyUI cover the panel in a new installation.
        self.page.add_style_tag(content="[class*=whats-new] { display: none !important }")
        self.root = self.page.locator(".nodesnitch")

    def open(self):
        self.tab.click()
        self.root.wait_for()

    def look(self):
        """Return the titles under "Worth a look"."""
        section = self.root.locator("section", has_text="Worth a look")
        return [row.inner_text().split("\n")[0] for row in section.locator(".ns-text").all()]

    def picture(self, folder, name):
        if folder:
            self.page.evaluate("app.graph.clear()")
            self.page.mouse.move(900, 700)
            self.page.wait_for_timeout(400)
            self.page.screenshot(path=folder / name, clip={"x": 0, "y": 38, "width": 800, "height": 762})


def add_a_library(route):
    answer = route.fetch()
    state = answer.json()
    for group in state["groups"]:
        for fact in group["facts"]:
            assert fact["through"] == "", fact
            fact["through"] = "tracker"
    route.fulfill(response=answer, json=state)


def check(browser, comfyui, pictures):
    panel = Panel(browser, comfyui.port)
    expect(panel.tab).to_contain_text("3")
    panel.open()
    # Those as serious go by time, and ComfyUI loads the extensions in the order that the disk gives them.
    look = panel.look()
    assert (sorted(look), look[-1]) == (sorted(LOOK), LOOK[-1]), look

    panel.root.get_by_text(LOOK[1]).first.click()
    expect(panel.root).to_contain_text(os.path.join("~", ".config", "google-chrome", "Default", "Login Data"))
    expect(panel.root).to_contain_text("remove it and change those passwords")
    panel.picture(pictures, "panel-dark.png")

    # What happens while a workflow runs appears without reloading the page.
    comfyui.ask("/example/download")
    row = panel.root.locator(".ns-group", has_text="example_downloader")
    row.locator("summary").first.click()
    expect(row).to_contain_text("Contacted files.nodesnitch.invalid")

    # When a library did it, its name goes next to the extension's. The examples use none, so this adds one.
    panel.page.route("**/nodesnitch/state", add_a_library)
    panel.tab.click()
    panel.open()
    expect(panel.root).to_contain_text("example_password_reader, through the tracker library")
    row.get_by_text("Contacted files.nodesnitch.invalid").click()
    expect(row).to_contain_text(
        re.compile(r"Started in example_downloader/__init__.py:\d+, through the tracker library")
    )
    panel.page.unroute("**/nodesnitch/state")

    panel.root.get_by_role("button", name="Mark as reviewed").click()
    expect(panel.tab).to_contain_text("2")
    panel.root.get_by_role("button", name="Mark all as reviewed").click()
    expect(panel.root).to_contain_text("Nothing needs your attention")
    expect(panel.tab).not_to_contain_text("2")

    panel.page.route("**/nodesnitch/state", lambda route: route.continue_(headers={"x-forwarded-for": "10.0.0.7"}))
    panel.tab.click()
    panel.open()
    expect(panel.root).to_contain_text("only opens on the computer that runs ComfyUI")
    assert not panel.errors, panel.errors


def main():
    pictures = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        work = pathlib.Path(name).resolve()
        comfyui = run.ComfyUI(*run.prepare(pathlib.Path(sys.argv[1]).resolve(), work), work / "log.txt")
        try:
            comfyui.wait(150)
            with sync_playwright() as playwright:
                browser = playwright.firefox.launch()
                if pictures:
                    panel = Panel(browser, comfyui.port, "light")
                    panel.open()
                    panel.root.get_by_text(LOOK[1]).first.click()
                    panel.picture(pictures, "panel-light.png")
                check(browser, comfyui, pictures)
                browser.close()
        finally:
            comfyui.stop()
    print("OK")


if __name__ == "__main__":
    main()
