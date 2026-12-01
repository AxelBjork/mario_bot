"""Detachable donor-inspired shell. All joints use genuine plates and pins."""
from geometry import X, Y, Z, axes, rotation


def add_shell(kart):
    section = "body-panels"
    r = rotation(Y, 90)
    for side in (-1, 1):
        for z in (300, 340):
            kart.pin(section, f"pod saddle stud pin {side}/{z}", (side*100,-10,z),
                     axes(-Y,X,Z), "89678")
            kart.put(section, f"pod saddle {side}/{z}", "3022", (side*110,-18,z-10), 4)
        kart.put(section, f"blue pod base {side}/230", "3020", (side*130,-26,230), 1, r)
        kart.put(section, f"blue pod base {side}/310", "3031", (side*150,-26,310), 1)
        # Donor curved 8x2 shells have an asymmetric LDraw origin. The
        # footprint centre is at local -40 Z, so the two ends are mirrored.
        kart.put(section, f"red pod body {side}", "42918", (side*130,-50,310), 4)
        kart.put(section, f"white side highlight {side}", "2431",
                 (side*160,-34,310), 15, r)
        # The two detachable exhaust stands mount on the outboard studs of
        # the seat plate. The barrel shapes are adapted for the live motors.
        x = -130 if side<0 else 150
        kart.put(section, f"exhaust wing {side}", "3031", (x-side*20,-66,210), 0)
        kart.put(section, f"exhaust pedestal {side}", "3022", (x,-74,190), 72)
        kart.put(section, f"exhaust round barrel {side}", "98100", (x,-98,190), 0)
        kart.put(section, f"exhaust yellow tip {side}", "4032a", (x,-106,190), 14)

    kart.put(section, "red hood shoulder", "3020", (10,-46,490), 4)
