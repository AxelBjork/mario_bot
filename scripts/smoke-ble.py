#!/usr/bin/env python3
"""Exercise the Linux GATT client on a private bus using a fake BlueZ service."""

import os
from pathlib import Path
import signal
import subprocess
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

ADAPTER = "/org/bluez/hci0"
ADDRESS = "AA:BB:CC:DD:EE:FF"
DEVICE = ADAPTER + "/dev_" + ADDRESS.replace(":", "_")
SERVICE = DEVICE + "/service0001"
CHAR = SERVICE + "/char0002"
UUID = "500592d1-74fb-4481-88b3-9919b1676e93"
GATT = "org.bluez.GattCharacteristic1"
PROPS = "org.freedesktop.DBus.Properties"
OBJECTS = {
    ADAPTER: {"org.bluez.Adapter1": {"Powered": True}},
    DEVICE: {"org.bluez.Device1": {
        "Connected": False, "ServicesResolved": True, "RSSI": dbus.Int16(-55), "UUIDs": [UUID],
    }},
    SERVICE: {"org.bluez.GattService1": {"UUID": UUID}},
    CHAR: {GATT: {"UUID": "50052901-74fb-4481-88b3-9919b1676e93", "Flags": ["notify", "write"]}},
}


class BlueZ(dbus.service.Object):
    @dbus.service.method("org.freedesktop.DBus.ObjectManager", out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self):
        return OBJECTS

    @dbus.service.method(PROPS, in_signature="ss", out_signature="v")
    def Get(self, interface, key):
        return OBJECTS[self.__dbus_object_path__][interface][key]

    @dbus.service.method("org.bluez.Adapter1", in_signature="a{sv}")
    def SetDiscoveryFilter(self, filters):
        assert filters["Transport"] == "le" and list(filters["UUIDs"]) == [UUID]

    @dbus.service.method("org.bluez.Adapter1")
    def StartDiscovery(self):
        pass

    @dbus.service.method("org.bluez.Adapter1")
    def StopDiscovery(self):
        pass

    @dbus.service.method("org.bluez.Device1")
    def Connect(self):
        OBJECTS[DEVICE]["org.bluez.Device1"]["Connected"] = True

    @dbus.service.method("org.bluez.Device1")
    def Disconnect(self):
        OBJECTS[DEVICE]["org.bluez.Device1"]["Connected"] = False

    @dbus.service.signal(PROPS, signature="sa{sv}as")
    def PropertiesChanged(self, interface, changes, invalidated):
        pass

    @dbus.service.method(GATT)
    def StartNotify(self):
        self.count = 0
        self.timer = GLib.timeout_add(50, self.report)

    def report(self):
        data = bytearray(54)
        data[:3] = bytes([1, 0x18, 60])
        data[38] = 46
        self.PropertiesChanged(GATT, {"Value": dbus.ByteArray(data)}, [])
        self.count += 1
        return True

    @dbus.service.method(GATT)
    def StopNotify(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None

    @dbus.service.method(GATT, in_signature="aya{sv}")
    def WriteValue(self, data, options):
        assert self.__dbus_object_path__ == CHAR and options["type"] == self.operation
        self.writes.append(bytes(data))
        if self.reject_motor and data[0] == 0x31:
            raise dbus.exceptions.DBusException(
                "Injected motor write rejection", name="org.bluez.Error.Failed"
            )


def main(binary):
    # The client only sees the throwaway session bus started below.
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = dbus.service.BusName("org.bluez", bus=bus, do_not_queue=True)
    objects = {path: BlueZ(name, path) for path in ["/", *OBJECTS]}
    hub = objects[CHAR]
    env = dict(os.environ, DBUS_SYSTEM_BUS_ADDRESS=os.environ["DBUS_SESSION_BUS_ADDRESS"])

    def exercise(*args, reject_motor=False):
        hub.reject_motor = reject_motor
        hub.writes = []
        hub.count = 0
        hub.timer = None
        loop = GLib.MainLoop()
        with subprocess.Popen([binary, *args], env=env, stderr=subprocess.PIPE, text=True) as proc:
            interrupted = False
            def check():
                nonlocal interrupted
                if proc.poll() is not None:
                    loop.quit()
                    return False
                if args[0] == "monitor" and hub.count >= 3 and not interrupted:
                    proc.send_signal(signal.SIGINT)
                    interrupted = True
                return True

            GLib.timeout_add(20, check)
            deadline = GLib.timeout_add_seconds(5, loop.quit)
            try:
                loop.run()
            finally:
                if proc.poll() is None:
                    proc.kill()
                GLib.source_remove(deadline)
                hub.StopNotify()
            _, errors = proc.communicate()
            if reject_motor:
                assert proc.returncode != 0 and "0x31 write failed" in errors, errors
            else:
                assert proc.returncode == 0, errors
        assert hub.count >= 2
        assert not OBJECTS[DEVICE]["org.bluez.Device1"]["Connected"]
        return hub.writes

    hub.operation = "request"
    OBJECTS[CHAR][GATT]["Flags"] = ["notify"]
    monitor_writes = exercise("monitor", ADDRESS)
    assert not monitor_writes
    for flag, hub.operation in [("write", "request"), ("write-without-response", "command")]:
        OBJECTS[CHAR][GATT]["Flags"] = ["notify", flag]
        packets = exercise("pulse", ADDRESS, "--arm", "10", "-10", "12")
        assert [p[0] for p in packets] == [0x34, 0x35, 0x50, 0x30, 0x50, 0x35, 0x31, 0x35, 0x50, 0x30]
        assert packets[6] == bytes.fromhex("31 00000000 00000000 0c000000 00000000 0af6 3f30")
        assert packets[-1] == bytes.fromhex("30 000000000000 3f00")
    packets = exercise("pulse", ADDRESS, "--arm", "10", "-10", "12", reject_motor=True)
    assert [p[0] for p in packets[-3:]] == [0x31, 0x50, 0x30]
    assert sum(p[0] == 0x31 for p in packets) == 1
    print("Private D-Bus verified discovery, monitor, both write modes, write rejection, brake and disconnect.")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        subprocess.run(["dbus-run-session", "--", sys.executable, __file__,
                        "--private", str(Path(sys.argv[1]).resolve())], check=True)
    elif len(sys.argv) == 3 and sys.argv[1] == "--private":
        main(sys.argv[2])
    else:
        raise SystemExit("usage: smoke-ble.py KART_BLE")
