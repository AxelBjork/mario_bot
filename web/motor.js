// One writer per connection. Stop immediately invalidates the mailbox.
// A dispatched write has a bounded time to settle before cleanup.
const WRITE_MS = 100;
const STATUS_MS = 200;
const COMMAND_MS = 100;
const REFRESH_MS = 200;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const clock = () => performance.now();

export class MotorGuard {
    constructor(link, protocol, encode, hooks = {}) {
        this.link = link;
        this.protocol = protocol;
        this.encode = encode;
        this.hooks = hooks;
        this.state = 'disarmed';
        this.reportAt = -Infinity;
        this.last = null;
    }

    report(data) {
        const now = clock();
        if (this.active && now - this.reportAt >= STATUS_MS) this.stop('Status gap');
        this.last = data?.feedback;
        this.reportAt = now;
        if (this.active) this.check(now);
    }

    get active() {
        return this.state === 'arming' || this.state === 'armed';
    }

    get healthy() {
        return this.last?.healthy && clock() - this.reportAt < STATUS_MS;
    }

    check(now = clock()) {
        if (!this.active) return false;
        if (!this.healthy) this.stop('Missing or unhealthy PU3 status');
        else if (this.servo && Math.abs(this.last.steering) > (this.state === 'arming' ? 2 : 20)) {
            this.stop('PU3 outside encoder limits');
        } else if (now >= this.expires) this.stop('Command expired');
        else if (now >= this.end) this.stop('Run limit reached');
        return this.active;
    }

    start({ servo, manual = false }) {
        if (this.state !== 'disarmed' || !this.healthy) throw Error('Wait for a healthy PU3 report');
        if (servo && Math.abs(this.last.steering) > 2) throw Error('Centre PU3 within ±2 counts');
        this.state = 'arming';
        this.servo = servo;
        this.reason = '';
        this.pending = null;
        this.expires = Infinity;
        this.end = clock() + 1500;
        this.done = this.run(manual);
        return this.done;
    }

    submit(reference, issuedAt, captureDeadline = Infinity) {
        if (!this.check() || this.state !== 'armed') return;
        const expires = Math.min(issuedAt + COMMAND_MS, captureDeadline);
        if (!(expires > clock()) || issuedAt > clock() || (!this.servo && reference.steering !== 0)) {
            this.stop('Invalid or expired command');
            return;
        }
        this.expires = expires;
        this.pending = { reference, issuedAt, expires };
    }

    stop(reason) {
        if (this.active) {
            this.state = 'stopping';
            this.pending = null;
            this.reason = reason;
            // A failed recording must never prevent the brake sequence.
            try { this.hooks.stopping?.(reason); }
            catch (error) { console.error('Stop recording failed', error); }
        }
        return this.done;
    }

    disconnect(reason) {
        this.stop(reason);
        this.state = 'offline';
        this.link.close();
    }

    async send(packet) {
        let timer;
        const start = clock();
        const deadline = new Promise((_, reject) => {
            timer = setTimeout(() => reject(Error('GATT write timeout')), WRITE_MS);
        });
        try {
            await Promise.race([this.link.write(Uint8Array.from(packet)), deadline]);
            if (clock() - start >= WRITE_MS) throw Error('GATT write timeout');
        } catch (error) {
            // The browser cannot cancel an outstanding GATT write. Disconnect
            // instead of racing it with another write or refreshing its lease.
            if (clock() - start >= WRITE_MS || error.message === 'GATT write timeout') {
                this.disconnect('GATT write timeout');
            }
            throw error;
        } finally {
            clearTimeout(timer);
        }
    }

    async run(manual) {
        const p = this.protocol;
        let failure = '';
        try {
            const setup = [p.timeout, p.watchdog, p.pwm, p.brake];
            if (this.servo) setup.push(p.position);
            setup.push(p.watchdog);
            for (const packet of setup) {
                if (!this.check()) return;
                await this.send(packet);
            }
            const configured = clock();
            while (this.check() && this.reportAt <= configured) await sleep(5);
            if (!this.check()) return;
            this.state = 'armed';
            this.end = clock() + (manual ? 350 : 120000);
            this.expires = clock() + (manual ? COMMAND_MS : 250);
            this.hooks.armed?.();
            let refresh = configured + REFRESH_MS;
            while (this.check()) {
                if (clock() >= refresh) {
                    refresh = clock() + REFRESH_MS;
                    await this.send(p.watchdog);
                } else if (this.pending) {
                    const { reference, issuedAt, expires } = this.pending;
                    this.pending = null;
                    if (clock() >= expires) {
                        this.stop('Queued command expired');
                        break;
                    }
                    let message;
                    try {
                        await this.send(this.encode(JSON.stringify(reference)));
                    } catch (error) {
                        message = error.message;
                        throw error;
                    } finally {
                        this.hooks.written?.(reference, issuedAt, message);
                    }
                } else {
                    await sleep(5);
                }
            }
        } catch (error) {
            failure = error.message;
            this.stop(failure);
        } finally {
            this.stop('Disarmed');
            // Release position mode before applying a brake to every output.
            // A rejected mode change must not suppress the brake attempt.
            for (const packet of [p.pwm, p.brake]) {
                if (this.state === 'offline') break;
                try {
                    await this.send(packet);
                } catch (error) {
                    failure ||= error.message;
                }
            }
            if (failure) this.disconnect(failure);
            if (this.state !== 'offline') this.state = 'disarmed';
            this.hooks.finished?.(this.reason, this.state === 'offline', failure);
        }
    }
}
