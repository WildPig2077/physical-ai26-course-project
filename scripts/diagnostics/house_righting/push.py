"""Offline reference for roof-righting development cases, before feedback.

The caller supplies either the known poses or a separate image-only estimate.
There is no case ID, simulator or online object state in this helper. Metres,
degrees and one command per 1/60 s. Apply controller.Controller
and obey the measured gate. All clearances are nominal, not physical passes.
"""
from __future__ import annotations

import numpy as np
from . import geometry as p

# Previously measured left-finger convex hull in the finger frame (micrometres).
# Right finger mirrors XY. Palm box conservative for the measured hull.
_FINGER = np.array([
    [10449,2583,147], [-10387,2534,132], [-10401,26309,167], [10360,26403,155],
    [10400,25253,19037], [8616,13989,51328], [8693,-133,50166], [-10389,25220,19188],
    [-5278,14293,53849], [5840,14274,53803], [-8623,-57,50953], [-8841,13918,50589],
    [6138,-21,53578], [-5481,-91,53725], [-8730,-24,36165],
]) * 1e-6
_BOX = np.array([[i,j,k] for i in (-1,1) for j in (-1,1) for k in (-1,1)])
_PALM = _BOX*[.03162,.104,.046]+[0.,0.,.020]
_BASE = np.array([[0.,-1.,0.], [1.,0.,0.], [0.,0.,1.]])
_TWIST = np.array([[1.,1.,0.], [-1.,1.,0.], [0.,0.,2**.5]])/2**.5
PREFIX = 440
GATE_END = 192


def _axes(angle):
    a = np.radians(angle)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c,s,0.],[-s,c,0.],[0.,0.,1.]])


def _hulls(q):
    q = np.asarray(q, float).reshape(-1,9)
    pos, R = p.arm.forward(q[:, :7])
    pos = pos @ _BASE.T + [3.3,.35,.28]
    RT = (_BASE @ R @ _TWIST).swapaxes(1,2)
    def finger(sign, offset):
        shape = _FINGER * [sign,sign,1.]
        shift = np.column_stack((np.zeros(len(q)), sign*offset, np.full(len(q),.0584)))
        return pos[:,None,:]+(shape+shift[:,None,:]) @ RT
    return pos, (finger(1, q[:,7]), finger(-1, q[:,8]), pos[:,None,:]+_PALM @ RT)


def geometry(q9, meta):
    """mm. Pushing and passive tips Z, palm local XY errors, palm Z, inner-face error."""
    pos, h = _hulls(q9)
    turn = int(meta["active"] == "right")
    d = np.array(meta["ridge_dir_xy"])
    local = np.array([[d[1],-d[0]], d])
    err = (pos[:, :2]-meta["palm_start_m"][:2]) @ local.T
    face = (h[turn][:,:,:2]-meta["palm_start_m"][:2]) @ d
    return 1000*np.column_stack((h[turn][:,:,2].min(1)-p.TABLE,
                h[1-turn][:,:,2].min(1)-p.TABLE, err, pos[:,2], face.min(1)-p.OPEN))


def gate(history):
    m = np.asarray(history[-4:])
    return bool(len(m)==4 and np.all(abs(m[:,0]-p.HEIGHT*1000)<=2.)
                and np.max(abs(np.diff(m[:,0]))*60)<15.
                and np.max(abs(m[:,2:4]))<=2. and np.max(abs(m[:,5]))<=2.5)


def _shape(q,start):
    a = np.vstack((np.tile(start,(30,1)),q,np.tile(q[-1],(30,1))))
    return (2*a[30:]+a[:-30])/3


def _clearance(vertices, origin, axes, half):
    # Conservative separating-axis lower bound with a box for the upright bridge.
    local = (vertices-origin) @ axes.T
    return np.maximum(local.min(axis=-2)-half, -local.max(axis=-2)-half).max(axis=-1).min()


def _segment(home, start, end, yaw, ridge):
    high = np.array([0.,0.,p.RAISE])
    goals = np.vstack((start+high, start+(1-p.ease(48))*high,
                       start-p.ease(54)*(start-end), end+p.ease(48)*high))
    base = np.column_stack((goals[:,1]-.35, 3.3-goals[:,0], goals[:,2]-.28))
    R = p.rotation(np.full(len(goals), yaw))
    q = np.tile(p.SEEDS[0], (len(goals),1))
    q[:,6] -= np.radians(yaw)
    q = p.arm.decode(q,base,R)
    pos, actual = p.arm.forward(q)
    if (np.linalg.norm(pos-base,axis=1).max()>.0001 or
            np.min(np.sum(actual*R,axis=(1,2))) < 1+2*np.cos(np.radians(.1))):
        raise ValueError("IK residual")
    arm = np.vstack((home+p.ease(96)*(q[0]-home), q[1:], q[-1]+p.ease(96)*(home-q[-1])))
    # Match the executed 00 reference's float32 quantization.
    arm = arm.astype(np.float32).astype(float)
    approach = _shape(arm[:144],home)
    push = arm[144:198]
    leave, cancel = arm[198:].copy(), np.vstack((arm[:143][::-1],home))
    for a in (leave,cancel):
        a[-96:,1] += np.radians(2.5)*p.ease(96)[:,0]
    leave, cancel = _shape(leave,push[-1]), _shape(cancel,approach[-1])
    pos, R = p.arm.forward(push[-1:])
    extra_goal = pos - .009*p.ease(18)*np.array([ridge[1],-ridge[0],0.])
    extra = p.arm.decode(np.tile(push[-1],(18,1)),extra_goal,np.tile(R,(18,1,1)))
    if np.linalg.norm(p.arm.forward(extra)[0]-extra_goal,axis=1).max()>.0001:
        raise ValueError("Extension IK residual")
    leave[:78] += (1-p.ease(78))*(extra[-1]-push[-1])
    return dict(approach=approach,push=np.vstack((push,extra)),exit=leave,cancel=cancel)


def path(q0, red_xy, red_yaw_deg, roll_deg=-90, green_xy=None, green_yaw_deg=0.):
    """Return segments and metadata. Never execute if meta['ok'] is False.

    A yaw half-turn with an opposite roll is the same triangle-end pose.
    The roll sign disambiguates which side of the axis the ridge occupies.
    """
    q0, red = np.asarray(q0,float), np.asarray(red_xy,float)
    home = np.r_[0.,np.deg2rad(-34),0.,-3*np.pi/4,0.,np.pi/2,np.pi/4,.04,.04]
    if (q0.shape!=(9,) or not np.allclose(q0,home,atol=.001,rtol=0) or red.shape!=(2,)
            or roll_deg not in (-90,90) or not np.isfinite(red).all()
            or not np.isfinite([red_yaw_deg,green_yaw_deg]).all()):
        raise ValueError("Invalid home, coordinates or roll")
    if green_xy is not None and (np.shape(green_xy)!=(2,) or not np.isfinite(green_xy).all()):
        raise ValueError("Invalid bridge coordinates")
    directed = (float(red_yaw_deg)+(180 if roll_deg>0 else 0)) % 360
    axes = _axes(directed)
    d = axes[1]
    start = np.r_[red,p.TABLE+p.TOOL+p.HEIGHT]+(p.RIDGE-p.OPEN+p.GAP)*d
    end = start-(p.GAP+p.TRAVEL)*d
    # Pick the legal wrist branch closest to home. No change of pushing direction.
    choices = []
    for yaw in (directed%180, directed%180+180):
        try:
            paths = _segment(q0[:7], start, end, yaw, d)
        except ValueError:
            continue
        chain = np.vstack((q0[:7],paths["approach"],paths["push"],paths["exit"]))
        cancel = np.vstack((paths["approach"][-1],paths["cancel"]))
        q = np.vstack((chain,cancel))
        rate = np.maximum(abs(np.diff(chain,axis=0)).max(0),abs(np.diff(cancel,axis=0)).max(0))*60
        margin = np.minimum(q-p.arm._LOW,p.arm._HIGH-q).min()
        side = "left" if abs(yaw-directed)>90 else "right"
        if not np.isfinite(q).all() or margin<=1e-5 or (rate>p.LIMIT).any():
            continue
        choices.append((float(np.max(abs(q[:,6]-q0[6]))),paths,yaw,side,q,margin,rate))
    if not choices:
        raise ValueError("No arm branch meets pose, joint or command rate limits")
    _, paths, yaw, side, q, margin, rate = min(choices,key=lambda v:v[0])
    _, hulls = _hulls(np.column_stack((q,np.full((len(q),2),p.OPEN))))
    floor = 1000*(min(v[:,:,2].min() for v in hulls)-p.TABLE)
    problems = [] if floor>=24. else ["table"]
    before = 1000*min(_clearance(v[:175],np.r_[red,p.TABLE+.017695],axes,
                                 np.array([.035356,.017678,.017695])) for v in hulls)
    if before<5.:
        problems.append("early_roof")
    obstacle = swept = None
    if green_xy is None:
        problems.append("missing_bridge")
    else:
        bridge = np.r_[green_xy,p.TABLE+.019277]
        bridge_axes = _axes(green_yaw_deg)
        half = np.array([.032129,.019278,.019277])
        obstacle = 1000*min(_clearance(v,bridge,bridge_axes,half) for v in hulls)
        # Approximate full upright tumble, allowing a 10 mm sliding base.
        box = np.r_[red,p.TABLE+.02502]-.022695*d+(_BOX*[.035356,.040374,.02502])@axes
        # Use separating axes of both footprints.
        a = _clearance(box,bridge,bridge_axes,half)
        b = _clearance(bridge+(_BOX*half)@bridge_axes,np.r_[red,p.TABLE+.02502]-.022695*d,
                       axes,np.array([.035356,.040374,.02502]))
        swept = 1000*max(a,b)
        if obstacle<5.:
            problems.append("tool_bridge")
        if swept<5.:
            problems.append("roof_bridge")
    return paths, dict(ok=not problems,violations=problems,active=side,hand_yaw_deg=yaw,
                       ridge_dir_xy=d[:2].tolist(),push_dir_xy=(-d[:2]).tolist(),
                       palm_start_m=start.tolist(),palm_end_m=(end-.009*d).tolist(),
                       min_joint_margin_deg=float(np.degrees(margin)),peak_rad_s=rate.tolist(),
                       tool_table_mm=float(floor),prepush_roof_mm=float(before),
                       tool_bridge_mm=obstacle,roof_bridge_mm=swept)
