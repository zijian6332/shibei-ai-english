"""Check the intermediate layout of the real sidebar on an isolated profile."""
from playwright.sync_api import expect, sync_playwright
from study_test_host import offline_profile
import server


def frames(page, reverse_after=None):
    return page.evaluate("""async (reverseAfter) => {
      const side = document.querySelector('#sidebar');
      const main = document.querySelector('#page');
      const label = side.querySelector('.nav span');
      const icon = side.querySelector('.nav > svg');
      const button = document.querySelector('#toggle');
      const measurements = [];
      const sample = () => {
        const box = side.getBoundingClientRect();
        return {width:box.width, left:box.left, right:box.right,
          page:main.getBoundingClientRect().left,
          opacity:Number(getComputedStyle(label).opacity),
          icon:icon.getBoundingClientRect().width};
      };
      measurements.push(sample());
      button.click();
      const start = performance.now();
      let reversed = false;
      while (performance.now() - start < 380 + (reverseAfter || 0)) {
        await new Promise(requestAnimationFrame);
        measurements.push(sample());
        if (reverseAfter && !reversed && performance.now() - start >= reverseAfter) {
          button.click();
          reversed = true;
        }
      }
      return measurements;
    }""", reverse_after)


def desktop_motion(page, collapsing):
    samples = frames(page)
    first, last = samples[0], samples[-1]
    assert first["width"] > last["width"] if collapsing else first["width"] < last["width"]
    low, high = sorted((first["width"], last["width"]))
    intermediate = [m for m in samples if low + 2 < m["width"] < high - 2]
    assert len(intermediate) >= 2, samples
    assert all(abs(m["right"] - m["page"]) < 1 for m in samples), samples
    assert all(m["icon"] == 20 for m in samples)
    assert any(0 < m["opacity"] < 1 for m in samples), samples
    assert last["opacity"] == (0 if collapsing else 1)
    assert last["width"] == (72 if collapsing else 222)
    print(f"PASS {'collapse' if collapsing else 'expand'} — {len(intermediate)} intermediate frames, synchronized content and stable icons")


def run(page):
    loc = page.locator
    loc(".hero").wait_for()
    desktop_motion(page, True)
    desktop_motion(page, False)
    reversed_samples = frames(page, reverse_after=80)
    assert any(72 < s["width"] < 222 for s in reversed_samples)
    assert reversed_samples[-1]["width"] == 222
    expect(loc("#toggle")).to_have_attribute("aria-expanded", "true")
    print("PASS reversal while the animation is still running")

    page.set_viewport_size({"width": 700, "height": 800})
    expect(loc("#sidebar")).not_to_be_visible()
    for opening in (True, False):
        samples = frames(page)
        assert all(abs(s["page"]) < 1 for s in samples)
        assert any(-s["width"] + 2 < s["left"] < -2 for s in samples)
        if opening:
            expect(loc("#sidebar")).to_be_visible()
            assert abs(samples[-1]["left"]) < 1
        else:
            expect(loc("#sidebar")).not_to_be_visible()
    print("PASS narrow window drawer slides in and out")

    page.set_viewport_size({"width": 1340, "height": 870})
    page.emulate_media(reduced_motion="reduce")
    page.keyboard.press("Control+Shift+s")
    assert loc("#sidebar").bounding_box()["width"] == 72
    assert page.evaluate("document.querySelector('#page').getBoundingClientRect().left") == 72
    page.reload()
    loc(".hero").wait_for()
    assert loc("#sidebar").bounding_box()["width"] == 72
    assert not page.evaluate("document.documentElement.classList.contains('sidebarMotion')")
    print("PASS reduced motion and restored setting without initial animation")


if __name__ == "__main__":
    with offline_profile(server) as (_, attach), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        page = browser.new_page(viewport={"width": 1340, "height": 870}, reduced_motion="no-preference")
        attach(page)
        try:
            run(page)
        finally:
            browser.close()
