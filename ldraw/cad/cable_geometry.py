"""Cable path samples and clearance boxes."""
import math
import numpy as np

from ldraw.cad.geometry import Y, Z
from ldraw.cad.prototype_checks import PoseBox

def cable_boxes(points, label):
    width, thickness = 16.0, 7.0
    boxes = []
    for i, (a,b) in enumerate(zip(points,points[1:]),1):
        a,b = np.asarray(a),np.asarray(b)
        spine = b-a
        length = np.linalg.norm(spine)
        direction = spine/length
        width_axis = np.cross(Y,direction)
        if np.linalg.norm(width_axis) < .20:
            width_axis = np.cross(Z,direction)
        width_axis /= np.linalg.norm(width_axis)
        frame = np.column_stack((width_axis,np.cross(direction,width_axis),direction))
        size = np.array([width,thickness,length+2])
        center = (a+b)/2
        half = np.abs(frame)@size/2
        boxes.append(PoseBox(f"{label} segment {i}",center-half,center+half,
                             "Oriented flat-lead envelope. Includes section allowance.",
                             center,frame,size))
    return boxes


def rounded_waypoints(points, radius_mm):
    """Fillet the centreline at waypoints while retaining connector tangents."""
    radius = radius_mm/.4
    line = np.asarray(points,dtype=float)
    directions = np.diff(line,axis=0)
    lengths = np.linalg.norm(directions,axis=1)
    directions /= lengths[:,None]
    trims = np.zeros(len(line))
    arcs = []
    for i,(incoming,outgoing) in enumerate(zip(directions,directions[1:]),1):
        turn = math.acos(np.clip(incoming@outgoing,-1,1))
        if turn<1e-6:
            continue
        trims[i] = radius * math.tan(turn/2)
        start = line[i] - trims[i]*incoming
        end = line[i] + trims[i]*outgoing
        inward = (outgoing-incoming)/np.linalg.norm(outgoing-incoming)
        center = line[i] + inward*radius/math.cos(turn/2)
        a,b = start-center,end-center
        cross = (b-a*math.cos(turn))/math.sin(turn)
        arcs.extend(center+a*math.cos(theta)+cross*math.sin(theta)
                    for theta in np.linspace(0,turn,5))
    if np.any(trims[:-1]+trims[1:]>=lengths):
        raise ValueError(f"{radius_mm:g} mm lead fillets overlap on this route")
    return [line[0],*arcs,line[-1]]
