import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { MotorGuard } from '../web/motor.js';
import { hub_protocol, hub_feedback, initSync, motor_packet } from '../web/pkg/kart_phone.js';

initSync({ module: readFileSync(new URL('../web/pkg/kart_phone_bg.wasm', import.meta.url)) });
const p = JSON.parse(hub_protocol());
const raw = new Uint8Array(54);
raw.set([1, 24, 60]);
raw[38] = 46;
const status = JSON.parse(hub_feedback(raw));
const packet = pf5 => ({ pf5, pf6: -pf5, steering: 0 });
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const clock = () => performance.now();
assert.throws(() => motor_packet(JSON.stringify(packet(26))));
assert.throws(() => hub_feedback(raw.slice(0, 40)));

async function exercise(mode, options = {}) {
    const writes = [];
    let closed = false, overlap = false, writing = false, issue;
    const link = {
        close() { closed = true; },
        async write(bytes) {
            overlap ||= writing;
            writing = true;
            writes.push([...bytes]);
            if (bytes[0] === 0x31 && !issue) {
                issue = clock();
                if (mode === 'stuck') await pause(160);
                if (mode === 'reject') { writing = false; throw Error('rejected'); }
                if (mode === 'late-stop' || mode === 'coalesce') await pause(38);
            }
            writing = false;
        },
    };
    let armed = false;
    const guard = new MotorGuard(link, p, motor_packet, {
        armed() {
            armed = true;
            guard.submit(packet(1), clock());
            setTimeout(() => {
                if (mode === 'late-stop' || mode === 'coalesce') {
                    guard.submit(packet(2), clock());
                    guard.submit(packet(3), clock());
                    if (mode === 'late-stop') guard.stop('release');
                }
                if (mode === 'stale') guard.submit(packet(2), clock() - 150);
                if (mode === 'pose') guard.submit(packet(2), clock(), clock() - 1);
                if (mode === 'disconnect') guard.disconnect('lost');
                if (mode === 'unhealthy') guard.report(null);
            }, 10);
        },
    });
    assert.throws(() => guard.start({ servo: true }));
    guard.report(status);
    if (mode === 'steer') {
        guard.report({feedback: { healthy:true, steering: 3 }});
        assert.throws(() => guard.start({servo:true}));
        return;
    }
    const timer = setInterval(() => {
        if (mode !== 'status' || !armed) guard.report(status);
        if (armed && ['status','pulse'].includes(mode)) guard.submit(packet(1), clock());
    }, 25);
    try {
        const session = guard.start({ servo: true, ...options });
        assert.throws(() => guard.start({ servo: true }));
        if (mode === 'cancel') guard.stop('cancel setup');
        await session;
    } finally { clearInterval(timer); }
    assert(!overlap, mode);
    const drive = writes.filter(w => w[0] === 0x31).map(w => w[17]);
    if (mode === 'cancel') assert.deepEqual(drive, []);
    else assert.deepEqual(writes.slice(0, 6), [p.timeout, p.watchdog, p.pwm, p.brake, p.position, p.watchdog]);
    if (mode === 'coalesce') assert.deepEqual(drive, [1,3]);
    else if (!['pulse','status','cancel'].includes(mode)) assert.deepEqual(drive, [1], mode);
    if (!['stuck','disconnect'].includes(mode)) assert.deepEqual(writes.slice(-2), [p.pwm,p.brake]);
    if (mode === 'pulse') {
        assert(writes.slice(6).some(w => w[0] === 0x35));
        assert(clock() - issue < 500);
    }
    if (mode === 'status') assert.match(guard.reason, /status/i);
    assert.equal(closed, ['stuck','disconnect','reject'].includes(mode));
    assert.equal(guard.state, closed ? 'offline' : 'disarmed');
    const count = writes.length;
    guard.submit(packet(9),clock());
    await pause(5);
    assert.equal(writes.length, count);
}
for (const mode of ['cancel','steer','late-stop','coalesce','stale','pose','reject','stuck',
    'disconnect','unhealthy','status','expired','pulse']) await exercise(mode, {manual:mode === 'pulse'});
console.log('Motor supervision passed setup, expiry, priority stop, coalescing, GATT faults and watchdog checks.');
