"""Produce steering plots from the same sweep sampled by the CAD validation."""


import numpy as np


def steering_plots(out, report, alternatives):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    points = report["points"]
    command = report["command_motor_deg"]
    data = {field: np.array([r[field] if r[field] is not None else np.nan for r in points])
            for field in points[0]}
    motor, angle = data["motor_deg"], data["equivalent_deg"]
    fig, axes = plt.subplots(3, 2, layout="constrained", figsize=(11.5, 10.5))
    fig.suptitle("72037 Track Edition | Direct-link steering coupon", fontsize=15, fontweight="bold")
    a,b,c,d,e,f = axes.flat
    a.plot(motor, data["left_deg"], label="Left wheel")
    a.plot(motor, data["right_deg"], label="Right wheel")
    a.plot(motor, angle, "k--", label="Equivalent")
    a.set(xlabel="Motor position (°)", ylabel="Steering angle (°)")
    a.legend()
    for side, color in (("left", "C0"), ("right", "C1")):
        b.plot(angle, data[f"{side}_deg"], color=color, label=f"{side} actual")
        b.plot(angle, data[f"ideal_{side}_deg"], color=color, linestyle="--", label=f"{side} ideal")
        c.plot(angle, data[f"{side}_error_deg"], color=color, label=side.capitalize())
    b.set(xlabel="Equivalent steering (°)", ylabel="Wheel angle (°)")
    c.set(xlabel="Equivalent steering (°)", ylabel="Actual minus ideal (°)")
    b.legend(fontsize="small", ncol=2)
    c.legend()
    d.plot(motor, data["angular_mechanical_advantage"], color="C2")
    d.set(xlabel="Motor position (°)", ylabel="Motor angle / equivalent angle (°/°)")
    for key, label in (("left", "Left wheel"), ("right", "Right wheel")):
        e.plot(motor, data[f"{key}_deg_per_motor_deg"], label=label)
    e.plot(motor, data["wheel_deg_per_motor_deg"], "k--", label="Equivalent")
    e.set(xlabel="Motor position (°)", ylabel="Steering sensitivity (° per motor degree)")
    e.legend()
    radius = data["turn_radius_mm"]
    f.plot(motor, radius, color="C3")
    f.set(xlabel="Motor position (°)", ylabel="Rear-midpoint turning radius (mm)", yscale="log")
    for item in axes.flat:
        item.grid(alpha=.22)
    for item in (a,d,e,f):
        for limit in command:
            item.axvline(limit, color="#777", alpha=.35, linestyle=":")
    fig.savefig(out / "steering-curves.png", dpi=170)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.1), layout="constrained")
    fig.suptitle("Track Edition | Steering architecture comparison", fontsize=15, fontweight="bold")
    for name, rows in (("Rack (kinematic)", alternatives["candidates"]["rack"]["points"]),
                       ("Bellcrank (kinematic)", alternatives["candidates"]["bellcrank"]["points"]),
                       ("Direct-link (CAD)", [r for r in points if 0 <= r["motor_deg"] <= command[1]])):
        x = [r["equivalent_deg"] for r in rows]
        for ax, side in zip(axes, ("left", "right")):
            ax.plot(x, [r[f"{side}_error_deg"] for r in rows], label=name)
            ax.set(xlabel="Equivalent steering (°)", ylabel=f"{side.capitalize()} wheel error (°)")
            ax.grid(alpha=.22)
    axes[0].legend(fontsize="small")
    fig.savefig(out / "architecture-comparison.png", dpi=170)
    plt.close(fig)
