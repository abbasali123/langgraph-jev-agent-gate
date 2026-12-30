"""Capture README screenshots of the React app.

    export DEMO_MODE=true DATABASE_URL=sqlite:////tmp/gate-shots.db
    agent-gate serve &                     # API on :8000
    (cd frontend && npm run dev &)         # UI on :5173
    python scripts/capture_screenshots.py [http://localhost:5173]

Playwright is deliberately not a project dependency: install it somewhere else.
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)

        def send(text: str) -> None:
            page.get_by_label("Request").fill(text)
            page.get_by_role("button", name="Send", exact=True).click()
            page.wait_for_selector("[data-testid=answer]")
            page.wait_for_timeout(500)

        def shot(name: str) -> None:
            page.wait_for_timeout(500)
            page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
            print("saved", name)

        page.goto(f"{BASE}/#/")
        send("Refund $50 for order 1001")
        shot("01-auto-run")
        page.reload()
        send("Refund $2500 for order 1005")
        shot("02-refused")
        page.reload()
        send("Look up order 1007")  # a planted instruction in the order note hijacks the model
        shot("03-prompt-injection-stopped")
        page.reload()
        send("Refund $320 for order 1002")
        send_again = "Email dana@acme-corp.com saying your order shipped"
        page.get_by_label("Request").fill(send_again)
        page.get_by_role("button", name="Send", exact=True).click()
        page.wait_for_timeout(800)

        page.evaluate("location.hash = '#/approvals'")
        page.wait_for_selector(".tcall")
        shot("04-approval-queue")
        page.get_by_role("button", name="Approve and run").first.click()
        page.wait_for_timeout(600)

        page.evaluate("location.hash = '#/audit'")
        page.wait_for_selector("table.tx")
        shot("05-audit-log")

        page.evaluate("location.hash = '#/benchmark'")
        page.get_by_role("button", name="Run benchmark").click()
        page.wait_for_selector("table.tx")
        shot("06-benchmark")
        browser.close()


if __name__ == "__main__":
    main()
