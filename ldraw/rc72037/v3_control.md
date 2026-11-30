# V3 bench commissioning

The acceptance record uses one outer, rearward motor output per side and a fixed 8T/24T reduction. Measure both sockets at the same low PWM and confirm which one turns more slowly before enclosing either box. The two rear motors have separate PF leads. Keep the hardware in a raised fixture while confirming direction and calibration.

## Initial BuWizz profile

| Control | Starting value or action |
| --- | --- |
| App / firmware | Record both versions and export or screenshot the profile. Use the supported BuWizz 3.0 Pro connection in the app. |
| PF A and B direction | Link both PF ports to one spring-centred vertical throttle. Pulse one at a time with the kart raised. Invert one output if pressing forward makes its tyre run backwards. Confirm equal travel direction with both motors linked. |
| PF current and power | Start at 1.2 A per PF output and use Slow mode if available in the installed profile. Start with a symmetric power curve capped at about 30% and gentle slope near centre. Adjust only after the motor moves the kart smoothly without repeated stalls. |
| Ramp | Start with roughly 0.5 s up and 0.4 s down on both PF outputs. Come to a stop before commanding reverse. Verify actual deceleration on the floor. |
| Steering control | Use the Center Steer module and the position-reporting 88013 on a PU port. Begin with the Light preset. At neutral, clock all arms straight and confirm the actual stops by hand. |
| Calibration | Start at the lowest PWM that reaches both stops reliably. Use a 7° stop offset if actual motor stops are near ±29°. Calibrate with the wheels raised, then reduce endpoints when the tested reserve is smaller. |
| Steering response | Keep the supported reference-rate value at the Light preset first. Reduce it if the linkage overshoots or oscillates. Check neutral return under load before adjusting any control gain. |

The app guide covers port linking, Power Curve, Ramp, current limit, Center Steer stops and the reference-rate limit. The PF drive is open-loop. The profile does not depend on electronic differential mixing, speed-dependent limits or the PU-only Constant Speed module. [BuWizz User Guide, pp. 29–33 and 48–55](https://buwizz.com/USERGUIDE.pdf) · [BuWizz app update 3.5.1](https://buwizz.com/buwizz-app-update-3-5-1/)

## Cable routing

Connect the 88013 to the left forward PU port. Take its cable up from the top of the motor, across the housing, down the outside of the left foot zone, and inward in front of the seat. The three centreline paths and plug envelopes are in the validation JSON. The routed steering centreline is approximately 181 mm before real bends and slack. The steering cable must stay clear of both increasing and decreasing steering angles. Check the actual length, strain relief and a small service loop before fixing it in position.

Run the two PF leads separately below the seat top. Avoid the rear socket under Mario's shifted deck. Seat the plugs before fitting the seat plates, and test the charging plug and button approach after lifting the seat top.

## Physical observations

| Stage | Record before advancing |
| --- | --- |
| 1. Rear boxes on bench | Slower socket verified at equal PWM. Each shoulder bush seats. For each gearbox, three input revolutions give one wheel revolution. Manually turn each box through at least five wheel revolutions in both directions. No uneven torque, binding, rub marks or tooth jumps. |
| 2. Steering on bench | Full linkage motion by hand, stop order, unloaded start current, backlash and centring from both directions. Test the lowest working centring power before increasing it. |
| 3. Rolling chassis | No wheel contact or slipping under push load. Measure static axle loads, clearance, left and right backlash, axle endplay, and unpowered coast. Verify all leads clear motion and both service controls can be reached with the seat top lifted. |
| 4. Raised powered checks | Verify forward, reverse, neutral and steering sign. Close the app or disconnect with the chassis raised to check actual stop behavior. Verify current readings and temperatures before starting a floor test. |
| 5. Low-power rolling | Slow straight starts, progressive braking and controlled reverse. Drive tight turns at walking pace. Record command latency, turn repeatability, gear skipping, wheel retention, current peaks and motor temperature after each timed run. |
| 6. Mario and bodywork | Dry-fit feet and gloves through the sweep. Secure all cables at their fixed supports and confirm charging and power access. Repeat the same walking-pace tests with the load installed. |
| 7. Review | Increase power only after repeatable control, stable temperatures and retention. Record top speed only if measured safely. It has no acceptance threshold. |

Record date, terrain, tyre condition, battery state, app and firmware versions, limits, ambient and motor temperatures, and the result of each stage. Retain the completed record with the build. CAD-passed and procurement-finalized status must be reviewed separately from physical acceptance.
