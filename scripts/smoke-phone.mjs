// Feed synthetic pixels through a MediaStream and the actual phone worker.
// Replace Web Bluetooth before the page loads. No hardware permissions needed.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { initSync, synthetic_preview } from '../web/sim-pkg/kart_phone.js';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.MARIO_PLAYWRIGHT_MODULE || 'playwright');
const [url, server] = process.argv.slice(2);
const read = path => readFileSync(new URL(path, import.meta.url));
initSync({module: read('../web/sim-pkg/kart_phone_bg.wasm')});
const demo = JSON.parse(read('../examples/demo-course.json'));
const pose = JSON.parse(read('../examples/demo-pose.json')).pose;
const { frame, course } = JSON.parse(synthetic_preview(JSON.stringify({course:demo,anchor_path:demo.path}),
    JSON.stringify(pose), 0));
course.rig.speed = .25;
course.stream = {width:960,height:720,deviceId:'mock-camera',facingMode:'environment',resizeMode:'none',zoom:1};
const browser = await chromium.launch();
const page = await browser.newPage({ignoreHTTPSErrors:true,viewport:{width:390,height:844},isMobile:true});
const errors = [];
page.on('pageerror', e => errors.push(e.message));
page.setDefaultTimeout(7500);
try {
    await page.addInitScript(() => {
        const device = new EventTarget();
        const ch = new EventTarget();
        window.writes = [];
        window.lost = () => {
            device.gatt.disconnect();
            device.dispatchEvent(new Event('gattserverdisconnected'));
        };
        ch.properties = {notify:true,write:true};
        ch.writeValueWithResponse = async data => window.writes.push([...data]);
        window.useNoResponse = () => {
            ch.properties = {notify:true,writeWithoutResponse:true};
            ch.writeValueWithoutResponse = ch.writeValueWithResponse;
            delete ch.writeValueWithResponse;
        };
        let reportTimer;
        ch.startNotifications = async () => {
            ch.value = new DataView(new ArrayBuffer(54));
            ch.value.setUint8(0,1); ch.value.setUint8(1,24); ch.value.setUint8(38,46);
            clearInterval(reportTimer);
            reportTimer = setInterval(() => ch.dispatchEvent(new Event('characteristicvaluechanged')), 40);
        };
        device.name = 'Fixture';
        device.gatt = {
            async connect() { this.connected = true; return this; },
            disconnect() { this.connected = false; },
            async getPrimaryService(uuid) {
                if (!uuid.startsWith('500592d1')) throw Error('Wrong service');
                return {getCharacteristic: async id => id.startsWith('50052901') ? ch : null};
            },
        };
        Object.defineProperty(navigator,'bluetooth',{value:{requestDevice:async () => device}});
    });
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#status').textContent.includes('Mock hub'));
    assert(!(await page.locator('#confirm').isVisible()));
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.evaluate(async ({frame,settings}) => {
        const cv = await (await import('/vision.js')).default();
        const {width,height,tags} = frame;
        const canvas = document.createElement('canvas');
        Object.assign(canvas,{width,height});
        const ctx = canvas.getContext('2d');
        const image = ctx.createImageData(width,height);
        const rgba = cv._malloc(image.data.length);
        const data = cv._malloc(tags.length*9*8);
        cv.HEAPF64.set(tags.flatMap(t=>[t.id,...t.corners.flat()]),data/8);
        if (!cv._render_tags(rgba,width,height,data,tags.length)) throw Error('render failed');
        image.data.set(cv.HEAPU8.subarray(rgba,rgba+image.data.length));
        cv._free(data); cv._free(rgba);
        setInterval(() => {
            if (window.blackout) ctx.clearRect(0,0,width,height);
            else ctx.putImageData(image,0,0);
        }, 42);
        window.cameraSettings = settings;
        navigator.mediaDevices.getUserMedia = async () => {
            const stream = canvas.captureStream(24);
            const [track] = stream.getVideoTracks();
            track.getSettings = () => settings;
            return stream;
        };
    }, {frame, settings:course.stream});
    const click = id => page.locator('#'+id).click();
    const wait = (id, text) => page.waitForFunction(([id,text]) =>
        document.getElementById(id).textContent.includes(text), [id,text]);
    await page.fill('#course',JSON.stringify(course));
    await click('load-course');
    await wait('setup-status','saved');
    await click('camera');
    await wait('pose','Rear axle');
    await click('arm');
    await wait('target','PF5');
    await page.evaluate(() => { window.blackout = true; });
    await wait('status','Disarmed');
    assert.equal(await page.evaluate(() => writes.length),0);
    await page.evaluate(() => { window.blackout = false; });
    await wait('pose','Rear axle');
    await page.waitForTimeout(150);
    assert.match(await page.textContent('#status'),/Disarmed/);
    const recording = async () => {
        const download = page.waitForEvent('download');
        await click('record');
        const file = await (await download).path();
        const ticks = execFileSync(server,['replay',file],{encoding:'utf8'}).trim().split('\n').map(line=>JSON.parse(line));
        assert(ticks.some(t=>t.computed.speed > 0));
        for (const tick of ticks) assert.deepEqual(tick.computed,tick.recorded);
        return JSON.parse(readFileSync(file));
    };
    const mock = await recording();
    assert.equal(mock.profile.profile_id,'mock');
    assert(mock.events.some(e=>e.kind==='stop'));
    await click('camera');
    await wait('pose','Rear axle');
    await click('arm');
    await wait('target','PF5');
    await click('stop');
    await wait('notice','Operator stop');
    await click('arm');
    await wait('target','PF5');
    await page.evaluate(()=>{ window.cameraSettings.zoom = 2; });
    await wait('notice','Camera settings changed');
    await wait('status','Disarmed');
    await click('camera');
    await wait('pose','Stream mismatch');
    await click('arm');
    await wait('notice','fresh tracked pose');
    await page.evaluate(()=>{ window.cameraSettings.zoom = 1; });
    await click('camera');
    await wait('pose','Rear axle');
    await click('connect');
    await wait('ble','healthy');
    await click('arm');
    await wait('notice','Confirm');
    await page.check('#confirm');
    await click('arm');
    assert.equal(await page.evaluate(()=>writes.length),0);
    assert(!(await page.isChecked('#confirm')));
    await page.fill('#profile',JSON.stringify({id:'simulated',speed_mps:.25,pf5:-12,pf6:14,
        angle_rad:.44,left_counts:12,right_counts:-12,command_delay_ms:80}));
    await page.check('#confirm');
    await click('arm');
    await page.waitForFunction(()=>writes.some(w=>w[0]===49 && w[17]===244 && w[18]===14));
    await page.evaluate(()=> window.dispatchEvent(new Event('pagehide')));
    await wait('status','Disarmed');
    const packets = await page.evaluate(()=>writes);
    assert.deepEqual(packets.slice(-2).map(p=>p[0]),[80,48]);
    const log = await recording();
    assert(log.events.some(e=>e.kind==='write' && e.pf6===14));
    assert(log.events.some(e=>e.kind==='feedback'));
    await page.check('#confirm');
    const button = page.locator('[data-channel="pf5"][data-value="10"]');
    await button.scrollIntoViewIfNeeded();
    const box = await button.boundingBox();
    await page.mouse.move(box.x+10,box.y+10);
    await page.mouse.down();
    await page.waitForFunction(()=>writes.some(w=>w[0]===49 && w[17]===10 && !w[18]));
    await page.mouse.up();
    await wait('notice','Released');
    await click('connect');
    await wait('status','Mock');
    assert.equal(await page.inputValue('#profile'), '');
    await page.evaluate(()=>{ window.useNoResponse(); window.writes.length = 0; });
    await click('connect');
    await wait('ble','healthy');
    await page.check('#confirm');
    await button.scrollIntoViewIfNeeded();
    const again = await button.boundingBox();
    await page.mouse.move(again.x+10,again.y+10);
    await page.mouse.down();
    await page.waitForFunction(()=>writes.some(w=>w[0]===49 && w[17]===10));
    await page.evaluate(()=>window.lost());
    await page.mouse.up();
    await wait('status','Offline');
    await wait('notice','Stop unconfirmed');
    const count = await page.evaluate(()=>writes.length);
    await page.waitForTimeout(250);
    assert.equal(await page.evaluate(()=>writes.length), count);
    assert.deepEqual(errors,[]);
    console.log('Chromium phone passed pixel tracking, blackout, operator stop, camera change, replay, both GATT write modes, page hide, release and link loss.');
} catch (error) {
    console.error(errors,await page.evaluate(()=>['status','notice','tracking','pose','ble','setup-status'].map(id=>document.getElementById(id)?.textContent)));
    throw error;
} finally {
    await browser.close();
}
