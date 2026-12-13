// One notification subscription per connection. No writes on connect.
export async function connectHub(protocol, decode, onReport, onLost) {
    if (!navigator.bluetooth) throw Error('Web Bluetooth unavailable. Check Chrome and HTTPS.');
    const device = await navigator.bluetooth.requestDevice({ filters: [{ services: [protocol.service] }] });
    let characteristic;
    let closed = false;
    function close() {
        if (closed) return;
        closed = true;
        device.removeEventListener('gattserverdisconnected', lost);
        characteristic?.removeEventListener('characteristicvaluechanged', report);
        if (device.gatt.connected) device.gatt.disconnect();
    }
    function lost() {
        close();
        onLost('Bluetooth disconnected');
    }
    function report(event) {
        const value = event.target.value;
        const bytes = new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
        if (bytes[0] !== protocol.status) return;
        try {
            onReport(JSON.parse(decode(bytes)));
        } catch {
            onReport(null);
        }
    }
    device.addEventListener('gattserverdisconnected', lost);
    try {
        const server = await device.gatt.connect();
        const service = await server.getPrimaryService(protocol.service);
        characteristic = await service.getCharacteristic(protocol.application);
        const properties = characteristic.properties;
        if (!(properties.notify || properties.indicate) || !(properties.write || properties.writeWithoutResponse)) {
            throw Error('Missing notification or write support');
        }
        characteristic.addEventListener('characteristicvaluechanged', report);
        await characteristic.startNotifications();
        if (closed || !device.gatt.connected) throw Error('Disconnected during setup');
        return {
            name: device.name || 'BuWizz',
            close,
            write(bytes) {
                if (closed || !server.connected) throw Error('Connection lost');
                return properties.write ? characteristic.writeValueWithResponse(bytes)
                    : characteristic.writeValueWithoutResponse(bytes);
            },
        };
    } catch (error) {
        close();
        throw error;
    }
}

export function mockHub(onReport) {
    const report = () => onReport({ feedback: { steering: 0, steer_type: 46, healthy: true, volts: 12 } });
    report();
    const timer = setInterval(report, 50);
    return { name: 'Mock hub', write: async () => {}, close: () => clearInterval(timer) };
}
