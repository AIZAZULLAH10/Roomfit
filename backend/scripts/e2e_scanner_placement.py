"""
Browser check of the scanner's 3D preview: scan a room, then exercise the
Rotate 360 / Move toggles, Reset and the floor-grid switch.

Needs both servers running (backend :8000, frontend :5500) and uses the Edge
that ships with Windows, so no Playwright browser download is required.

Checks, printed as PASS/FAIL:
  * the viewer really uses the solved camera (elevation and field of view —
    <model-viewer> silently ignores values it cannot parse)
  * a drag does nothing while both toggles are off
  * Rotate turns the piece; Move moves it and re-aims the camera
  * every move asks the backend for a fresh occlusion layer
  * Reset returns to the starting placement; the floor grid switches modes off
  * no console errors

Screenshots of each step are written to --out for a visual check.

Usage (from backend/, venv active):
    python scripts/e2e_scanner_placement.py storage/uploads/<photo>.jpg
    python scripts/e2e_scanner_placement.py photo.jpg --room "Bedroom" --type beds --out shots
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = "http://127.0.0.1:5500/pages/scanner.html"

_failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _failures
    _failures += 0 if ok else 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("photo", help="room photo to scan")
    parser.add_argument("--room", default="Living Room")
    parser.add_argument("--type", default="sofas", help="furniture subcategory")
    parser.add_argument("--out", default="e2e_shots", help="folder for screenshots")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        errors: list[str] = []
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        occlusion_calls: list[int] = []
        page.on("response", lambda r: "/api/occlusion" in r.url and occlusion_calls.append(r.status))

        print(f"Scanning {args.photo} as {args.room} / {args.type} ...")
        page.goto(SITE)
        page.wait_for_function("document.querySelectorAll('#furniture-category option').length > 1", timeout=120_000)
        page.select_option("#furniture-category", args.room)
        page.wait_for_function("!document.getElementById('furniture-type').disabled", timeout=60_000)
        page.select_option("#furniture-type", args.type)
        page.select_option("#budget-select", "99999999")
        page.set_input_files("#room-image", args.photo)
        page.click("#analyze-btn")
        page.wait_for_selector("#staged-mode-rotate:not([hidden])", timeout=300_000)
        page.wait_for_function("document.querySelector('.staged-model3d').loaded === true", timeout=120_000)
        page.wait_for_timeout(1500)

        stage = page.locator("#staged-stage")

        def camera() -> dict:
            return page.evaluate("""() => {
                const v = document.querySelector('.staged-model3d');
                const o = v.getCameraOrbit();
                return { attr: v.getAttribute('camera-orbit'), transform: v.style.transform,
                         phi: o.phi * 180 / Math.PI, fovAttr: parseFloat(v.getAttribute('field-of-view')),
                         fov: v.getFieldOfView() };
            }""")

        def piece_on_screen() -> tuple[float, float]:
            box = stage.bounding_box()
            m = re.search(r"translate\(([-\d.]+)%, ([-\d.]+)%\)", camera()["transform"])
            return (box["x"] + box["width"] * (0.5 + float(m[1]) / 100),
                    box["y"] + box["height"] * (0.5 + float(m[2]) / 100))

        def drag(x: float, y: float, dx: float, dy: float) -> None:
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + dx, y + dy, steps=15)
            page.mouse.up()
            page.wait_for_timeout(700)

        start = camera()
        check("viewer uses the solved elevation", abs(start["phi"] - float(start["attr"].split()[1][:-3])) < 0.01,
              f"{start['phi']:.2f} deg")
        check("viewer uses the photo's field of view", abs(start["fov"] - start["fovAttr"]) < 0.01,
              f"{start['fov']:.2f} deg")
        stage.screenshot(path=str(out / "1_start.png"))

        x, y = piece_on_screen()
        drag(x, y, 150, 0)
        check("drag does nothing while toggles are off", camera()["attr"] == start["attr"])

        page.click("#staged-mode-rotate")
        box = stage.bounding_box()          # the click may have scrolled the page
        drag(box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.75, box["width"] / 4, 0)
        turned = camera()["attr"]
        check("Rotate turns the piece", turned != start["attr"], turned)
        stage.screenshot(path=str(out / "2_rotated.png"))

        page.click("#staged-mode-move")
        check("only one mode on at a time",
              page.get_attribute("#staged-mode-rotate", "aria-pressed") == "false")
        before = camera()["transform"]
        x, y = piece_on_screen()
        drag(x, y, -160, 40)
        check("Move moves the piece", camera()["transform"] != before, camera()["transform"])
        stage.screenshot(path=str(out / "3_moved.png"))
        page.wait_for_timeout(1500)
        check("move asked for a fresh occlusion layer", occlusion_calls == [200] * len(occlusion_calls)
              and len(occlusion_calls) >= 1, str(occlusion_calls))

        page.click("#staged-mode-move")
        page.click("#staged-reset")
        page.wait_for_timeout(1500)
        check("Reset returns to the start", camera()["attr"] == start["attr"])
        stage.screenshot(path=str(out / "4_reset.png"))

        if page.is_visible("#staged-floor-debug"):
            page.click("#staged-mode-rotate")
            page.click("#staged-floor-debug")
            check("floor grid switches the drag modes off",
                  page.get_attribute("#staged-mode-rotate", "aria-pressed") == "false")
            page.click("#staged-floor-debug")

        check("no console errors", not errors, "; ".join(errors[:3]))
        browser.close()

    print(f"\n{'All checks passed' if not _failures else f'{_failures} check(s) failed'} - screenshots in {out}/")
    return 1 if _failures else 0


if __name__ == "__main__":
    sys.exit(main())
