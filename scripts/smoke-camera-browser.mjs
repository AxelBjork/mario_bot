import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium, devices } = require(process.env.MARIO_PLAYWRIGHT_MODULE || 'playwright');
const url = process.argv[2] || 'https://localhost:8444/';
const browser = await chromium.launch();
try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true, viewport: { width: 1280, height: 900 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url);
    await page.locator('#track-points [data-point]').first().waitFor();
    assert.equal(await page.locator('#track-points [data-point]').count(), 8);
    const floor = async () => page.locator('#floor-tags [data-tag]').evaluateAll(nodes =>
        nodes.map(node => node.getAttribute('transform')));
    const anchors = await floor();
    assert.equal(anchors.length, 6);
    const route = () => page.locator('#track-center').getAttribute('d');
    const initialRoute = await route();
    await page.locator('#track-points [data-point="2"]').press('ArrowUp');
    assert.notEqual(await route(), initialRoute);
    assert.deepEqual(await floor(), anchors);
    await page.getByRole('button', { name: 'Reset track' }).click();
    assert.equal(await route(), initialRoute);
    const handle = await page.locator('#track-points [data-point="5"] .point-hit').boundingBox();
    const xHandle = handle.x + handle.width / 2;
    const yHandle = handle.y + handle.height / 2;
    await page.mouse.move(xHandle, yHandle);
    await page.mouse.down();
    await page.mouse.move(xHandle - 8, yHandle - 12, { steps: 4 });
    await page.mouse.up();
    assert.notEqual(await route(), initialRoute);
    assert.deepEqual(await floor(), anchors);
    await page.getByRole('button', { name: 'Reset track' }).click();
    assert.equal(await route(), initialRoute);
    await page.getByRole('button', { name: 'Synthetic camera', exact: true }).click();
    await page.locator('#camera-pose-label').filter({ hasText: 'Pose fit' }).waitFor();
    assert(await page.locator('.map-surface #camera-image').isVisible());
    assert(await page.locator('.map-surface #map').isHidden());
    assert.equal(await page.locator('#playback-toggle').getAttribute('data-playing'), 'false');

    await page.getByRole('button', { name: 'Run from here' }).click();
    await page.locator('#camera-status[data-outcome="completed"]').waitFor();
    await page.locator('#camera-frame-label').filter({ hasText: 'Captured at' }).waitFor();
    const scrub = value => page.locator('#timeline').evaluate((input, value) => {
        input.value = value;
        input.dispatchEvent(new Event('input'));
    }, value);
    await scrub(8300);
    const kartPose = async () => (await page.locator('#kart').getAttribute('transform'))
        .match(/-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi).map(Number);
    const selected = await kartPose();
    const x = Number(await page.locator('#camera-x').inputValue());
    await page.locator('#camera-x').fill(String(x + 0.15));
    await page.locator('#camera-frame-label').filter({ hasText: 'Start pose at 8.30 s' }).waitFor();
    await page.getByRole('button', { name: 'Run from here' }).click();
    await page.locator('#camera-status[data-outcome="completed"]').waitFor();
    await scrub(0);
    assert.equal(await page.locator('#actual-speed').textContent(), '0.00 m/s');
    assert((await kartPose()).every((value, i) => Math.abs(value - selected[i]) < 1e-10));

    await page.getByText('Observation faults', { exact: true }).click();
    await page.locator('#camera-delay').fill('300');
    await page.getByRole('button', { name: 'Run from here' }).click();
    await page.locator('#camera-status[data-outcome="tracking_lost"]').waitFor();
    assert.match(await page.locator('#camera-status').textContent(), /0\.0 cm travelled before stopping/);
    await page.getByRole('button', { name: 'Show fast lap' }).click();
    assert(await page.getByRole('button', { name: 'Show fast lap' }).isHidden());
    await page.getByRole('button', { name: 'Edit track' }).click();
    assert(await page.locator('.map-surface #map').isVisible());
    assert(await page.locator('.map-surface #camera-image').isHidden());
    assert.deepEqual(errors, []);
    await page.close();

    const mobile = await browser.newPage({ ...devices['Pixel 7'], ignoreHTTPSErrors: true });
    await mobile.goto(url);
    await mobile.getByRole('button', { name: 'Synthetic camera', exact: true }).click();
    await mobile.locator('#camera-pose-label').filter({ hasText: 'Pose fit' }).waitFor();
    const canvas = await mobile.locator('#camera-image').boundingBox();
    assert(canvas.x >= 0 && canvas.x + canvas.width <= mobile.viewportSize().width);
    await mobile.close();
    console.log('Chromium verified anchor editing, fixed tags, the merged viewport, camera trials, and mobile preview.');
} finally {
    await browser.close();
}
