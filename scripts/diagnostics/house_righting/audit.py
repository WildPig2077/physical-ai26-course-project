"""Offline verification for House Assembly fallen-roof development runs.

Use python -m scripts.diagnostics.house_righting.audit at the checkout root.
No simulation, training or privileged input to the vision estimator. A rejected
push remains in the denominator. A damaged archive fails verification. An
earlier recovery, stable pose at step 440 and final stacking are separate events.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.advanced.house_stability_probe import probe
from scripts.diagnostics import house_xy_yaw_audit as shared
from scripts.diagnostics import house_xy_yaw_rollout as yaw, house_yaw_commands
from . import controller, gate_adjust as trim, gate_lead, place_trim, push, raised_push, side_plan, vision
from . import audit_reposition, early_lift as lift, grasp_dwell, release_guard, ridge_reseat as reseat, ridge_track as track
from .rollout import (add_checkpoint_argument, add_grasp_height_argument, add_height_arguments, add_pilot_argument,
                      case_specs, check_checkpoint, height_mm, load_side_model, pilot_indices)

K = push.PREFIX
SPEC = list(yaw.reset.cases(yaw.SEED, True))
SHAPES, CFG = shared.constants()
POSE = ("red_xy", "red_yaw_deg", "roll_deg", "green_xy", "green_yaw_deg")
LINKS = [f"panda_link{i}" for i in range(8)]+["panda_hand", "panda_leftfinger", "panda_rightfinger"]
TARGETS = ["table", "green_block", "red_block", "wall0", "wall1", "wall2"]+LINKS

# The original launchers used different module names and did not hash
# every dependency. Their declared manifest is pinned, never used as a path or
# imported. We still recompute perception, commands and outcomes in this tree.
LEGACY = {
    "run_e.py": "b7d65939af74b6efb8b8ef1f6b96f637cc2e59a45dbc2bd7cb0dc93cf75186c0",
    "upright_push.py": "11254072fd15ed4e8eaab912899b250cd0cf77fb5df85319ca837a28e0fdfcf5",
    "e_controller.py": "52b20a7b4d7ae043de871338c4662be1a6ca19ca2f71af78a0ca89cd8d3a6770",
    "fallen_vision.py": "ebebfaf608b6a058adab2bb3b927f871503c64d3f57146bac67489ffc7503265",
    "visible.py": "287a9d838fccbfdc47c577e32959a319e14a5e47d026fb50079db2c91db4ee68",
    "push_fallen.py": "de04e24729e6cfe16605c1a1f7bcbbb769a7a7e355fa8c495aaa92bcb3cdd5bf",
    "run_yaw.py": "fd2c5ed9ca78333c3002c48d4455cdb72d13ffc9abfec40b267226c799e1cbdd",
    "house_xy_yaw_reset.py": "abe295278eb4102c28d927df1eeafa8500b9900d918a6f3a0a5d3fdffd96eed0",
    "house_visual_il.py": "53c615c4e1b0f167bde436a54932c2d2702e4bf6418926e44a8e697babe6c3b7",
    "house_yaw_commands.py": "f192ab9a9631916ebd136a2ec2473fa436bb198cd9bb8e6ee493ef8ba806fabf",
    "eval_house_assembly_paired.py": "d7792164824d0eb6009da71c3ee1a7702983535a49a478f3b2882f13df4a1626",
    "eval_house_visual_il.py": "d3a3b2c1ed743ef38a49c361d050c38800654bef36ac125ad0d8d8eeb65bf714",
    "house_visual_contact.py": "563de4965a3e22fa8e8579deb3a474151c09f48c60ca514983af6e23c520c7a0",
    "house_xy_yaw_vision.py": "84fec501e645770e4bdea68d5dbdf599dc6ca069c8541d07333313c98ceb4a9c",
    "model.npz": "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1"
}
LEGACY_RAISED = {
    "run_e_raise.py": "116a5f342673b0c26718e649c12125f38ce304ac8d84c9409ce859726d4ccaf6",
    "raise_push.py": "ee39267ee88a1911d37b5e81bd4348b9abf59d180a06081dbb3da05ff259ea7d",
}
LEGACY_HEIGHTS = {
    2: LEGACY_RAISED,
    3: {
        "run_e_raise3.py": "bcaadfe2a9e8d97dc1b13985a64682d69d56133ca96ca8b27f24e8e98a91ffba",
        "raise_push3.py": "7333b529ac3d5b13ef6e6acaec15edb3187f3631e090af5a3b4760d565f133df",
    },
    4: {
        "run_e_raise4.py": "f52070e286d2b0418e98764a4d61ec92e930223a9eab7ffc1816944ff29c2cbf",
        "raise_push4.py": "29f7565f21056d81931663d71ed985b75806e220e62f3d47c527ec2c72b6bd4c",
    },
}
LEGACY_YAW_9318 = "b13fa5a936517fc50a8675015e1f844a02f86f41b024a8d516e5128da9de62a1"
LEGACY_SCENE = {
    "success": "db5d0e2a6fbc13efa8271bcd9f2fb16ab19b0e8dd4fe2b8de10a821744e7e14d",
    "startup": "75c977ef9e059ad1d7f75449444895027689cb6dfbc4e65c8f683da53f811244",
}


def require(ok, field):
    if not ok:
        raise ValueError(field)


def same(a, b, field, tol=0):
    require(np.shape(a)==np.shape(b) and np.allclose(a,b,rtol=0,atol=tol), field)


def same_info(recorded, expected, field, tol=1e-6):
    """Check control diagnostics, including strings, Boolean flags and numeric arrays."""
    require(isinstance(recorded, dict) and recorded.keys()==expected.keys(), field+" keys")
    for key, value in expected.items():
        item = recorded[key]
        if isinstance(value, dict):
            same_info(item, value, field+" "+key, tol)
        elif isinstance(value, (bool, str)) or value is None:
            require(type(item) is type(value) and item==value, field+" "+key)
        else:
            require(np.asarray(item).dtype.kind in "iuf", field+" "+key)
            same(item,value,field+" "+key,tol)


def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def rotate(q, p):
    q = np.asarray(q, float)
    length = np.linalg.norm(q, axis=-1, keepdims=True)
    require(np.all(abs(length-1)<.001), "non-unit orientation")
    q = q/length
    v = q[...,1:]
    return p+2*np.cross(v,q[...,:1]*p+np.cross(v,p))


def check_measures(t):
    # Independent forward kinematics from measured joints versus measured links.
    pos, hulls = push._hulls(t["joint_pos"])
    err = np.linalg.norm(pos-t["link_pos_m"][:,8], axis=-1).max()
    for i, sign in enumerate((1,-1)):
        local = push._FINGER*[sign,sign,1.]
        world = t["link_pos_m"][:,9+i,None,:]+rotate(t["link_quat_wxyz"][:,9+i,None,:],local)
        err = max(err,np.linalg.norm(world-hulls[i],axis=-1).max())
    require(err < .0003, "FK disagrees with measured palm/finger links")
    red, green = t["red_quat_wxyz"], t["green_quat_wxyz"]
    r = t["red_position"]+rotate(red,[-.019756,.004291,.000128])
    g = t["green_position"]+rotate(green,[.015462,.005959,.001876])
    def dot(a,b):
        return (a*b).sum(-1)

    def deg(x):
        return np.degrees(np.arccos(np.clip(x,-1.,1.)))

    rz, rx = rotate(red,[-2**-.5,2**-.5,0]), rotate(red,[-2**-.5,-2**-.5,0])
    gz, gx = rotate(green,[-.9483661,-.31717777,0]), rotate(green,[0.,0.,1.])
    gy = rotate(green,[.31717777,-.9483661,0])
    span, thick, height = [dot(r-g,axis) for axis in (gx,gy,gz)]
    gap = height-.019277-.017678*dot(rz,gz)
    low = gap-.035355*abs(dot(rx,gz))-.017695*abs(dot(np.cross(rz,rx),gz))
    for color,center,z in (("red",r,rz),("green",g,gz)):
        same(t[color+"_center_m"],center,color+" center",1e-6)
        same(t[color+"_speed_m_s"],np.linalg.norm(t[color+"_lin_m_s"],axis=-1),color+" speed",1e-6)
        same(t[color+"_tilt_deg"],deg(z[:,2]),color+" tilt",.06)
    same(t["yaw_align_deg"],deg(abs(dot(rx,gx))),"yaw",.06)
    for key,value in dict(span_offset=span,thick_offset=thick,up_offset=height,planar_error=np.hypot(span,thick),
                          support_gap=gap,lowest_gap=low,finger_open_sum=t["joint_pos"][:,7:].sum(1),
                          tcp_clearance=t["tcp_pos_m"][:,0,2]-r[:,2]-.017678).items():
        same(t[key+"_m"],value,key,1e-6)
    return float(err*1000)


def check_samples(t, row, scene):
    n = row["steps"]
    require(K<=n<=1200 and t["step_dt_s"].item()==1/60, "invalid duration")
    s = np.arange(n+1)
    same(t["step"],s,"clock")
    same(t["episode_step"],s+5,"episode clock")
    same(t["camera_frames"],np.repeat((1+s//2)[:,None],2,axis=1),"camera clock")
    for key,names in dict(camera_order=["front","wrist"],contact_order=list(yaw.replay.CONTACTS),
                          sensor_names=LINKS,target_names=TARGETS).items():
        require(t[key].tolist()==names, key)
    shapes = dict(joint_pos=(9,),joint_vel=(9,),contacts=(7,),pair_N=(11,17,3),roof_bridge_norm_N=(),
                  link_pos_m=(11,3),link_quat_wxyz=(11,4),tcp_pos_m=(3,3),table_count=(2,),table_patch=(2,32,8))
    shapes.update({key:() for key in yaw.paired.SCALARS})
    for name in ("red","green"):
        for suffix in ("position","quat_wxyz","center_m","lin_m_s","omega_rad_s"):
            shapes[name+"_"+suffix]=(4 if suffix=="quat_wxyz" else 3,)
    for key,shape in shapes.items():
        require(t[key].shape==(n+1,*shape) and np.isfinite(t[key]).all(),"incomplete "+key)
    require(((t["table_count"]>=0)&(t["table_count"]<32)).all(),"saturated contact buffer")
    for name,size in (("action",n),("commands",K),("followup",775 if row["executed_followup"] else 0)):
        a = t[name]
        require(a.dtype==np.float32 and a.shape==(size,8) and np.isfinite(a).all()
                and np.isin(a[:,7],(-1.,1.)).all(), name)
    require(sha(t["action"][:K])==sha(t["commands"])==row["command_sha256"],"prefix bytes")
    state = scene["state"]
    for key in ("joint_pos","joint_vel"):
        same(t[key][0],state[key],key+" at start")
    for name in ("green","red"):
        for key in ("position","quat_wxyz"):
            same(t[name+"_"+key][0],state["object_"+key][name+"_block"],name+" initial "+key)
        for key,suffix in (("lin_vel","lin_m_s"),("ang_vel","omega_rad_s")):
            same(t[name+"_"+suffix][0],state["object_"+key][name+"_block"],name+" first "+key)
            same(state["reset"]["object_"+key][name+"_block"],[0.]*3,name+" reset "+key)
    require(t["warmup_contacts"].shape==(5,7),"incomplete warmup")
    same(t["warmup_contacts"],np.float32(scene["forces_N"])[:,:7],"warmup contacts")
    same(t["warmup_contacts"][-1],t["contacts"][0],"warmup gap")
    require(t["warmup_pair_N"].shape==(5,11,17,3) and np.isfinite(t["warmup_pair_N"]).all(),"warmup pairs")
    same(t["warmup_pair_N"][-1],t["pair_N"][0],"warmup pair gap")
    force = np.linalg.norm(t["pair_N"],axis=-1)
    c = t["contacts"]
    same(force[:,9:11,2],c[:,3:5],"fingers on roof",.001)
    same(force[:,9:11,1].max(1),c[:,5],"fingers on bridge",.001)
    same(force[:,:,3:6].max((1,2)),c[:,6],"wall",.001)
    require(np.all(abs(c[:,0])<=t["roof_bridge_norm_N"]+1e-5),"impossible support force")
    return force, check_measures(t)


def start(scene, row, t, index, kind, *, pilot_seed=yaw.SEED):
    require(type(index) is int and index in pilot_indices(pilot_seed), "wrong pilot case")
    f, _, red, green, roll = (SPEC[index] if pilot_seed==yaw.SEED else
                              case_specs([index],pilot_seed=pilot_seed)[index])
    state = scene["state"]
    require(row["kind"]==kind and row["index"]==scene["index"]==index and scene["family"]==f["family_id"] and scene["variant"]=="E"
            and t["case_seed"].item()==row["seed"]==state["seed"]==f["family_seed"],"wrong case")
    require(state["warmup_steps"]==5 and not scene.get("hold") and state["lighting"]==[5000.,5600.]
            and row["initial_state_sha256"]==yaw.evidence.fingerprint(state), "wrong start")
    same(state["reset"]["joint_pos"],[0,np.deg2rad(-34),0,-3*np.pi/4,0,np.pi/2,np.pi/4,.04,.04],"home",1e-6)
    same(state["reset"]["joint_vel"],np.zeros(9),"initial velocity")
    same(state["warmup_action"],state["reset"]["joint_pos"][:7]+[1.],"warmup action")
    require(state["instruction"]=="pick up the triangle and stack it on top of the bridge.","wrong instruction")
    for color,angle,axis in (("red",red,[-2**-.5,-2**-.5,0]),("green",green,[0.,0.,1.])):
        name = color+"_block"
        goal = scene["goals"][name]
        height,orientation = ((CFG.RED_NOMINAL_POS[2],CFG.RED_FLAT_BASE_ROT_WXYZ) if color=="red" else
                              (CFG.GREEN_NOMINAL_POS[2],CFG.GREEN_FLAT_TOP_ROT_WXYZ))
        expected = yaw.reset.target(f[color+"_center_xy_m"],angle,roll if color=="red" else 0.,
                                    float(np.float32(height)),np.asarray(orientation,np.float32),*SHAPES[name],
                                    .017695-.017678 if color=="red" else 0.)
        shared.same(goal,expected,name+" target")
        same(state["reset"]["object_position"][name],goal["root_m"],name+" reset origin",1e-6)
        quat = state["reset"]["object_quat_wxyz"][name]
        same(quat,goal["quat_wxyz"],name+" reset orientation",1e-6)
        a = np.deg2rad(angle)
        same(rotate(quat,axis),[np.cos(a),np.sin(a),0],name+" axis",2e-5)
        if color=="red":
            same(rotate(quat,[-2**-.5,2**-.5,0]),np.sign(roll)*np.array([np.sin(a),-np.cos(a),0]),
                 "wrong fallen side",2e-5)
    return dict(red_xy=f["red_center_xy_m"],red_yaw_deg=red,roll_deg=roll,
                green_xy=f["green_center_xy_m"],green_yaw_deg=green)


def frames(folder,row,scene):
    front = {}
    for key in ("pos_m","quat_wxyz","intrinsics"):
        same(scene["cameras"]["front"][key],row["new_cameras"]["front"][key],"fixed front camera",1e-6)
    for i in (0,K):
        cams = scene["cameras"] if not i else row["new_cameras"]
        for name in ("front","wrist"):
            key = f"step{i:04d}-{name}"
            with Image.open(folder/(key+".png")) as im:
                img = np.asarray(im)
            require(img.dtype==np.uint8 and img.shape==(480,640,3) and sha(img)==row["frame_sha256"][key],key)
            require(cams[name]["frame"]==1+i//2 and cams[name]["rgb_sha256"]==sha(img),name+" metadata")
            if name=="front":
                front[i]=img
    return front


def estimate(img,cal):
    return vision.estimate(img,cal["pos_m"],cal["quat_wxyz"],cal["intrinsics"])


def check_prefix(t,row,scene,known,image,force,planner=push,*,raise_mm=None,gate_trim=False,recovery=False,lift_rgb=None,ridge_reseat=False,ridge_track=False):
    mm = height_mm(planner is raised_push and raise_mm is None, raise_mm)
    kind, state = row["kind"], scene["state"]
    require(row.get("recovery", False) is recovery and (not recovery or gate_trim), "recovery protocol")
    require(row.get("ridge_track", False) is ridge_track and (not ridge_track or ridge_reseat), "episode tracking flag")
    require(row.get("ridge_reseat", False) is ridge_reseat and (not ridge_reseat or lift_rgb is not None), "episode reseat flag")
    require(("early_lift" in row) == (lift_rgb is not None), "episode early lift flag")
    planner = side_plan if recovery else raised_push
    correction = gate_lead if recovery else trim
    require(("gate_trim" in row)==gate_trim and (not gate_trim or
            (kind=="vision" and mm==3 and isinstance(row["gate_trim"],dict))), "gate trim protocol")
    q, v = t["joint_pos"], t["joint_vel"]
    meta, paths = dict(ok=False,violations=["stationary_control"]), None
    if kind=="hold":
        require(not row["input"],"unexpected control input")
    else:
        pose = known if kind=="known" else estimate(image,scene["cameras"]["front"])
        if kind=="vision":
            require((pose["reason"],pose["ok"])==(row["input"]["reason"],row["input"]["ok"]),"initial detection")
        else:
            require(row["input"]["ok"] and row["input"]["reason"]=="setpoint","initial setpoint")
        if not pose.get("ok",True):
            meta = dict(ok=False,violations=[pose["reason"]])
        else:
            for key in POSE:
                same(row["input"][key],pose[key],"initial "+key,1e-6)
            # Gate the recorded input again after checking the RGB estimate. Small
            # cross-platform contour differences must not feed through a second IK.
            try:
                kwargs = {key:row["input"][key] for key in POSE}
                paths,meta = planner.path(q[0],**kwargs,raise_mm=mm) if mm else push.path(q[0],**kwargs)
            except ValueError:
                meta = dict(ok=False,violations=["ik_rejected"])
    for key in ("ok","violations"):
        require(row["plan"][key]==meta[key],"plan "+key)
    require(row["plan"].get("push_raise_mm")==meta.get("push_raise_mm"),"wrong height intervention")
    if paths:
        require(row["plan"]["active"]==meta["active"],"pushing finger")
        for key in ("hand_yaw_deg","tool_table_mm","prepush_roof_mm","tool_bridge_mm","roof_bridge_mm"):
            same(row["plan"][key],meta[key],key,.002)
        for key in ("ridge_dir_xy","push_dir_xy","palm_start_m","palm_end_m"):
            same(row["plan"][key],meta[key],key,1e-7)
        if recovery:
            extras = ("tilt_deg","face_shift_mm","original_violations","original_tool_bridge_mm","ik_error_um")
            for key in extras:
                require((key in row["plan"])==(key in meta),"recovery plan fields")
                if key == "original_violations":
                    require(row["plan"].get(key)==meta.get(key), key)
                elif key in meta:
                    same(row["plan"][key],meta[key],key,.002)
        m = (side_plan if recovery else push).geometry(q[:K+1],meta)
        same(m,t["measured_finger_mm"],"measured finger locations",1e-5)
    c = t["contacts"][:K+1]
    hazard = (c[:,6]>0)|(force[:K+1,:,0].max(1)>0)
    premature = c[:,3:6].max(1)>0
    hazard[0]=premature[0]=False
    issued = False
    gate = row["gate"]
    if meta.get("ok"):
        a = paths["approach"]
        i = next(i for i in range(len(a),push.GATE_END+1)
                 if push.gate(m[:i+1]) or (hazard|premature)[:i+1].any() or i==push.GATE_END)
        issued = bool(push.gate(m[:i+1]) and not (hazard|premature)[:i+1].any())
        require(gate["step"]==i and gate["passed"]==issued, "first gate")
        same(m[i-3:i+1],gate["last_four_mm"],"gate history",1e-5)
        if issued:
            premature[i+1:]=False
            if lift_rgb is not None:
                if hazard[:lift.STEP+1].any():
                    event = dict(applied=False, reason="alarm")
                else:
                    paths["push"], paths["exit"], event = (track if ridge_track else reseat if ridge_reseat else lift).choose(
                        paths["push"], paths["exit"], lift.STEP-i, q[lift.STEP], meta, row["input"],
                        lift_rgb, scene["cameras"]["front"])
                same_info(row["early_lift"], event, "early lift decision", 2e-4)
        refs = np.vstack([a,np.tile(a[-1],(i-len(a),1))]+
                         ([paths["push"],paths["exit"]] if issued else [paths["cancel"]]))
        refs = np.vstack((refs,np.tile(refs[-1],(K-len(refs),1))))
        same(refs,t["nominal_arm"],"reference trajectory",3e-6)
        ctl = controller.Controller(q[0])
        prefix = np.array([ctl.update(ref,q[j],v[j]) for j,ref in enumerate(t["nominal_arm"])])
        if gate_trim and i>trim.START:
            require(len(a)==trim.START, "gate trim start")
            lead = {"qd": v[trim.START]} if recovery else {}
            expected_trim = correction.pulse(q[trim.START], a[-1], row["input"], **lead)
            same_info(row["gate_trim"],expected_trim,"gate trim")
            for j in range(trim.START,i):
                prefix[j] = correction.adjust(prefix[j],expected_trim,j)
        if ridge_track and issued:
            for j in range(track.START, track.END):
                if hazard[:j+1].any():
                    break
                prefix[j] = track.adjust(prefix[j], refs[j-1], refs[j], q[j], v[j], j, event)
        require(ctl.clips==row["rate_limited_steps"],"rate limiter")
        require((abs(np.diff(np.vstack((q[0,:7],prefix[:,:7])),axis=0))*60<=push.p.LIMIT).all(),"command rate")
    else:
        require(not gate and not row.get("plan",{}).get("ok",False),"unexpected gate or accepted plan")
        prefix = np.tile(np.float32(state["warmup_action"]),(K,1))
        same(prefix[:,:7],t["nominal_arm"],"stationary reference")
    if gate_trim and (not gate or gate["step"]<=trim.START):
        require(row["gate_trim"]=={}, "trim without a wait")
    if lift_rgb is not None and not issued:
        same_info(row["early_lift"], lift.skipped(), "early lift skipped")
    same(prefix,t["commands"],"recorded push/hold",1e-6)
    require(row["push_started"]==issued,"push decision")
    alerts = np.flatnonzero(hazard|premature)
    expected = [[int(j),float(c[j,6]),float(force[j,:,0].max()),float(max(c[j,3:6]))] for j in alerts]
    same(row["alarms"],expected,"alarm steps",.001)
    if gate:
        same(gate["alarm"],[a for a in expected if a[0]<=gate["step"]],"gate alarms",.001)
    return meta, issued


def handoff(row, t, image, model, meta, issued, *, recovery=False, refined_handoff=False):
    cal = row["new_cameras"]["front"]
    post = estimate(image,cal)
    require(post["reason"]==row["after"]["reason"] and post["ok"]==row["after"]["ok"],
            "handoff image classification")
    want = issued and post["reason"]=="upright_more_likely" and not row["alarms"]
    require(row["planned_followup"]==want, "handoff decision")
    executed = False
    end = ("control_complete" if row["kind"]=="hold" else
           "plan_rejected" if not meta["ok"] else "no_visual_handoff")
    if want:
        try:
            if recovery:
                pose, cmd, plan, guard = grasp_dwell.plan(
                    model,t["joint_pos"][K],image,cal,grasp_dwell.reference(row),
                    **({"refine":True} if refined_handoff else {}),
                    **({"retry_ridge":True} if row.get("retry_ridge") else {}),
                    **({"extra_drop_mm": row["ridge_extra_drop_mm"]} if row.get("ridge_extra_drop_mm") else {}))
            else:
                pose = yaw.from_image(image,cal,visible=False)
                cmd, plan = yaw.make_plan(house_yaw_commands.plan,model,t["joint_pos"][K],pose)
        except (ValueError,RuntimeError) as exc:
            require(row["planning_error"]==f"{type(exc).__name__}: {exc}", "planning failure")
            end = "followup_planning_error"
        else:
            if recovery:
                same_info(row.get("grasp_guard"),guard,"approach clearance",2e-4)
                require(plan.get("violations")==row["followup_plan"].get("violations"),"handoff violations")
            executed = bool(cmd is not None and plan.get("ok") and not plan.get("violations"))
            require(plan.get("ok")==row["followup_plan"].get("ok"),"handoff IK")
            for color in ("red","green"):
                if pose[color] is not None:
                    for key in ("xy_m","yaw_deg"):
                        same(row["pose_input"][color][key],pose[color][key],"handoff "+key,1e-6)
            end = "followup_plan_rejected"
            if executed:
                if recovery and row["steps"] > K + place_trim.DECIDE:
                    q = t["joint_pos"]
                    cmd, brake = place_trim.adjust(cmd,q[K+place_trim.EARLY],q[K+place_trim.DECIDE])
                    same_info(row.get("place_trim"),brake,"placement brake",2e-5)
                if recovery and row["steps"] > K + release_guard.DECIDE:
                    pickup = q[K+release_guard.FIRST:K+release_guard.LAST+1]
                    cmd, delay = release_guard.adjust(cmd,pickup,q[K+release_guard.EARLY],q[K+release_guard.DECIDE],
                                                      trim_applied=brake["applied"], micro=refined_handoff)
                    same_info(row.get("place_delay"),delay,"release timing",2e-5)
                same(t["followup"],cmd,"v4 plan",3e-6)
                same(t["action"][K:],t["followup"][:row["steps"]-K],"v4 command execution")
                end = "sustained_stack" if row["stacked"] else "stack_timeout"
    require(("grasp_guard" in row)==(recovery and want and end!="followup_planning_error"),
            "unexpected approach intervention")
    require(("place_delay" in row)==(recovery and executed and row["steps"] > K+release_guard.DECIDE),
            "unexpected release intervention")
    require(("place_trim" in row)==(recovery and executed and row["steps"] > K+place_trim.DECIDE),
            "unexpected placement intervention")
    require(row["termination"]==end and row["executed_followup"] is executed,"unexpected termination")
    require(row["stacked"] is (executed and end=="sustained_stack"), "inconsistent stack flag")
    require(row["steps"]>K if executed else row["steps"]==K,"extra or missing steps")


def righted(row,t):
    # The first observation is unscored. The final 30 samples of the prefix
    # are a separate outcome from any earlier consecutive 30-step recovery.
    c = t["contacts"]
    conditions = dict(red_upright=t["red_tilt_deg"]<=10,green_upright=t["green_tilt_deg"]<=10,
        red_still=t["red_speed_m_s"]<.015,green_still=t["green_speed_m_s"]<.015,
        bridge_load=c[:,1]>0,roof_load=c[:,2]>0,separate=(c[:,0]==0)&(t["roof_bridge_norm_N"]==0),
        clear_fingers=(c[:,3:6]==0).all(1))
    ok = np.logical_and.reduce(list(conditions.values()))[1:K+1]
    hits = np.flatnonzero(np.convolve(ok.astype(int),np.ones(30,int),"valid")==30)+30
    reported = row["righting"]
    require(reported["first_step"]==K-29 and reported["last_step"]==K and reported["passed"]==bool(ok[-30:].all())
            and reported["valid_steps"]==ok[-30:].sum() and reported["qualifying_steps"]==
            {k:int(v[K-29:K+1].sum()) for k,v in conditions.items()}, "righting outcome")
    return int(hits[0]) if len(hits) else None


def check_stop(n, stacked, hits):
    require(stacked==bool(len(hits)) and (K < n == hits[0] <= 1200 if len(hits) else n in (K,1200)),
            "incorrect first sustained result")


def outcome(row,t,force,fk_err,meta,issued):
    first = righted(row,t)
    pr = probe(t)
    hits = np.flatnonzero(pr["original"])
    n = row["steps"]
    check_stop(n, row["stacked"], hits)
    report = yaw.visual.contact_report(t["contacts"],t["warmup_contacts"],row["stacked"])
    for key,val in report.items():
        if isinstance(val,float):
            same(row["support"][key],val,"support "+key,1e-4)
        else:
            require(row["support"][key]==val,"support "+key)
    w = slice(1,K+1)
    c = t["contacts"]
    wall = force[1:,:,3:6].max()
    table = force[1:,:,0].max()
    bridge = force[1:,:,1].max()
    premature = t["roof_bridge_norm_N"][w].max()
    pre_unsafe = max(force[w,:,0].max(),force[w,:,1].max(),force[w,:,3:].max(),premature)>0
    right = bool(row["righting"]["passed"])
    same(row["final_pair_error_mm"],1000*float(t["planar_error_m"][-1]),"final position",.0001)
    same(row["final_yaw_error_deg"],t["yaw_align_deg"][-1],"final orientation",1e-5)
    active = meta.get("active") if issued else None
    tilt = t["red_tilt_deg"][w]
    move = t["red_center_m"][K,:2]-t["red_center_m"][0,:2]
    touch = np.flatnonzero(c[w,3 if active=="left" else 4]>0)+1 if issued else []
    if issued and "reposition" in row:
        touch = touch[touch > row["gate"]["step"]]
    # These are the lowest measured finger vertices, not contact points.
    tips = t["measured_finger_mm"][:,0] if issued else None
    full = slice(row["gate"]["step"]+18,row["gate"]["step"]+73) if issued else None
    return dict(index=row["index"],kind=row["kind"],plan_ok=int(meta["ok"]),
        rejection="+".join(meta["violations"]),gate_step=row["gate"].get("step"),
        pushed=int(issued),finger=active,alarms=len(row["alarms"]),max_fk_error_mm=fk_err,
        first_touch=int(touch[0]) if len(touch) else None,
        first_tip_mm=tips[touch[0]] if len(touch) else None,
        median_contact_tip_mm=np.median(tips[touch]) if len(touch) else None,
        median_plateau_tip_mm=np.median(tips[full]) if issued else None,
        max_plateau_tip_mm=tips[full].max() if issued else None,
        left_touch_ticks=int((c[w,3]>0).sum()),right_touch_ticks=int((c[w,4]>0).sum()),
        min_red_tilt_deg=tilt.min(),red_tilt_440_deg=tilt[-1],red_shift_440_mm=np.linalg.norm(move)*1000,
        first_righted_step=first,ever_righted=int(first is not None),righted_at_440=int(right),
        phase1_unsafe=int(pre_unsafe),clean_push_righted=int(issued and right and not pre_unsafe and not row["alarms"]),
        phase1_roof_bridge_N=premature,phase1_arm_bridge_N=force[w,:,1].max(),
        phase1_arm_table_N=force[w,:,0].max(),phase1_wall_N=force[w,:,3:6].max(),
        arm_bridge_N=bridge,arm_table_N=table,wall_N=wall,
        self_N=force[1:,:,6:].max(),warmup_wall_N=report["warmup_wall_peak_N"],
        visual_state=row["after"]["reason"],planned=int(row["planned_followup"]),
        executed=int(row["executed_followup"]),steps=n,termination=row["termination"],
        stacked=int(row["stacked"]),first_stack_step=int(hits[0]) if len(hits) else None,
        final_support_steps=report["last_terminal_support_steps"],supported_30=int(pr["supported"][-1]),
        final_static_geometry_steps=int(pr["eligible"][-30:].sum()),
        final_peak_red_mm_s=t["red_speed_m_s"][-30:].max()*1000,
        final_peak_green_mm_s=t["green_speed_m_s"][-30:].max()*1000,
        pair_error_mm=t["planar_error_m"][-1]*1000,yaw_error_deg=t["yaw_align_deg"][-1])


def load(path):
    return json.loads(path.read_bytes())


def check_height(record, mm):
    require(type(record.get("raise_mm")) is int and record["raise_mm"]==mm
            and record.get("raise_push") is bool(mm),"height intervention")


def check_ridge_height(record, mm, field, *, pre_ridge=False, retry_ridge=False, pre_retry=False):
    """Old runners had no field. Current runners always write a float, even at zero."""
    key = "ridge_extra_drop_mm"
    if pre_ridge:
        require(key not in record and mm == 0. and not retry_ridge and "retry_ridge" not in record,
                field+" ridge height")
    else:
        require(type(record.get(key)) is float and record[key] == mm, field+" ridge height")
        if pre_retry:
            require("retry_ridge" not in record and not retry_ridge, field+" ridge retry")
        else:
            require(record.get("retry_ridge") is retry_ridge, field+" ridge retry")


def _check_pixel_margin(record, enabled, field, *, archived=False):
    valid = ("pixel_margin" not in record and not enabled) if archived else record.get("pixel_margin") is enabled
    require(type(enabled) is bool and valid, field+" pixel margin")


def _check_lift(record, field, early_lift, ridge_reseat, ridge_track, *, episode=False):
    """Optional flags are present only when enabled. Reject JSON 1 and 0."""
    for key, want in (("early_lift",early_lift), ("ridge_reseat",ridge_reseat), ("ridge_track",ridge_track)):
        if episode and key=="early_lift" and want:
            event = record.get(key)
            valid = (isinstance(event,dict) and type(event.get("applied")) is bool
                     and isinstance(event.get("reason"),str))
            if valid and "tracking" in event:
                valid = (ridge_track and isinstance(event["tracking"],dict)
                         and type(event["tracking"].get("enabled")) is bool)
        else:
            valid = (record.get(key) is True) if want else key not in record
        require(type(want) is bool and valid, field+" "+key.replace("_"," ")+" flag")


def audit(folder,index,kind,model,planner=push,legacy=False,*,raise_mm=None,pilot_seed=yaw.SEED,gate_trim=False,recovery=False,refined_handoff=False,ridge_extra_drop_mm=0.,pre_ridge=False,retry_ridge=False,pixel_margin=False,
          early_lift=False,ridge_reseat=False,ridge_track=False,pre_retry=False,pre_margin=False):
    mm = height_mm(planner is raised_push and raise_mm is None, raise_mm)
    grasp_dwell.validate_extra_drop(ridge_extra_drop_mm, refined_handoff, retry_ridge)
    row,scene = load(folder/"summary.json"),load(folder/"reset.json")
    require(row.get("refined_handoff",False) is refined_handoff and (not refined_handoff or recovery), "episode release flag")
    _check_lift(row, "episode", early_lift, ridge_reseat, ridge_track, episode=True)
    require((not early_lift or refined_handoff) and (not ridge_reseat or early_lift)
            and (not ridge_track or ridge_reseat), "episode lift protocol")
    check_ridge_height(row, ridge_extra_drop_mm, "episode", pre_ridge=legacy or pre_ridge,
                       retry_ridge=retry_ridge, pre_retry=pre_retry)
    require(not pixel_margin or recovery, "pixel margin requires recovery")
    _check_pixel_margin(row, pixel_margin, "episode", archived=legacy or pre_ridge or pre_margin)
    if not legacy:
        check_height(row,mm)
    for name in ("reset.json","trace.npz"):
        require(yaw.replay.digest(folder/name)==row[name.split(".")[0]+"_sha256"],"digest "+name)
    with np.load(folder/"trace.npz",allow_pickle=False) as f:
        t = dict(f)
    known = start(scene,row,t,index,kind,pilot_seed=pilot_seed)
    images = frames(folder,row,scene)
    lift_rgb = None
    if early_lift:
        key = "step0236-front"
        with Image.open(folder/(key+".png")) as im:
            lift_rgb = np.asarray(im)
        require(lift_rgb.dtype == np.uint8 and lift_rgb.shape == (480,640,3)
                and sha(lift_rgb) == row["frame_sha256"][key], "early lift RGB")
    force,err = check_samples(t,row,scene)
    require("reposition" not in row or (recovery and kind == "vision" and gate_trim and mm == 3),
            "Unexpected reposition protocol")
    extra = audit_reposition.verify(folder, t, row, scene, images[0], force) if recovery else None
    if extra is not None:
        meta, issued = extra
        if early_lift:
            same_info(row["early_lift"], lift.skipped(), "early lift during reposition")
    else:
        meta,issued = check_prefix(t,row,scene,known,images[0],force,raise_mm=mm,gate_trim=gate_trim,recovery=recovery,
                                   lift_rgb=lift_rgb,ridge_reseat=ridge_reseat,ridge_track=ridge_track)
    handoff(row,t,images[K],model,meta,issued,recovery=recovery,refined_handoff=refined_handoff)
    result = outcome(row,t,force,err,meta,issued)
    result["pilot_seed"] = pilot_seed
    result["assigned_raise_mm"] = mm
    # Read actual load from the independently checked contact matrix. If
    # repositioning, the final push starts at the second gate, not step 1.
    side = result["finger"]
    window = slice(row["gate"]["step"]+1 if "reposition" in row and side else 1, K+1)
    result.update(active_peak_N=float(force[window,9+int(side=="right"),2].max()) if side else 0.,
                  bilateral_steps=row["support"]["bilateral_steps"])
    if early_lift:
        event = row["early_lift"]
        result.update(early_lift_applied=int(event["reason"]=="early_lift"), early_lift_reason=event["reason"],
                      early_lift_mm=event.get("lift_mm", 0.))
        if ridge_reseat:
            result.update(ridge_reseat_applied=int(event["reason"]=="ridge_reseat"),
                          ridge_reseat_mm=event.get("stroke_mm",0.), ridge_reseat_deg=event.get("yaw_deg",0.))
            if ridge_track:
                tracking = event.get("tracking", {})
                result.update(ridge_track_enabled=int(tracking.get("enabled",False)),
                              ridge_miss_mm=tracking.get("outside_mm",0.))
    if recovery:
        extra = row.get("reposition", {})
        result.update(reposition=int(bool(extra)), pre_gate_step=extra.get("gate", {}).get("step"),
                      reposition_status=extra.get("status", ""))
        if pixel_margin:
            margin = extra.get("first", {}).get("pixel_margin", {})
            result.update(pixel_margin_selected=int(bool(margin)), rho_mm=margin.get("rho_mm"),
                          remaining_margin_mm=margin.get("remaining_margin_mm"))
    return result


def check_source(path, recorded):
    raw = path.read_bytes()
    variants = [raw]
    if path.suffix==".py":
        lf = raw.replace(b"\r\n",b"\n")
        variants.extend((lf,lf.replace(b"\n",b"\r\n")))
    require(recorded in {hashlib.sha256(b).hexdigest() for b in variants},"source mismatch "+path.name)


# The recorded entry points share the d954ae5 scene and motion libraries.
# Check these files as complete versions. Never import code from an archive.
ARCHIVED = {
    "rollout.py": ("c1baa9a8c3403b4c52e7a8f78b69631681e291e4f75f5011e01bf8e164daf40f", (9317,9318), False),
    "run_gate.py": ("77223cb8176d740bd03c99e61dfbbe1f3cc144e239f0409f1e183a31a2eebb78", (9318,), True),
    "rollout9321.py": ("c8292c7343edb90eb13aa0f36fd5f24289cd248a698f375f56c16814f9a7afe5", (9321,), False),
    "run_gate9321.py": ("131b27a8963e81af854efdf83cb2657095879ac14880eeb96cd5d9def627c285", (9321,), True),
}
BASE_YAW = "3a63db707da7b802a34df85e730a6fd60731cb2b43e387e5996334be2900c949"
TRIM_POLICY = "84a5ed86c62a96a7642546c73ca2a4d82fe6f15c24f0256b31b3815df7b274ad"


# The #72 runner recorded the trim flag. Two later copies extend only
# the accepted seed list. All three use the same motion kernels.
# One frozen development build could retry a path which had already
# received the +3 mm offset. Permit only that exact archived set of files.
# Every recorded path, reference and command must also match a fresh
# reconstruction using today's conservative guard or the audit fails.
FIRST_RECOVERY_RUNNER = "f7e5a074b2112fcd83175cdb7412c4f3a1593a69e883354d9bb8f64aaf07d814"
FIRST_SIDE_PLAN = "8bd4afc9f2a6586b3f557d9beac4491b2b99ae367b2f97eb72ac35ddd0f9b728"
FIRST_DWELL = "30c485f8fa9ad07d0e6348f24edd8001029e6ce35fa69e7ae9137b784880da32"
FIRST_RELEASE = "7e94505e78e670093f562e6b53c01fced0e116c73ac2695bfb30675440c63828"
GUARDED_SIDE_PLAN = "7ac14a268cc60e8d4f452524856e3eec98a01c17db9e9198348cd01b3a2ac37f"


PRE_RECOVERY = {
    "056bc81b7aaa35812f27d92f339495b5a498b02e646948599a333251db1dd6e1": (9323,),
    "6ae3954d55adf98903fea29df474eab7f5cf73f125cb15e9c1ec66ee94f04fec": (9317,9318,9321),
    "7a06c9a0a6f34d085646bd7edbb7a66675ac12dae3144f15ca8de1b29c8fdc82": (9322,),
}


def _pre_ridge_runner(manifest):
    """Only named older launchers predate both the checkpoint and height options."""
    require(isinstance(manifest, dict) and all(isinstance(v, str) for v in manifest.values()),
            "source inventory")
    runner = manifest.get("rollout.py")
    return (runner == FIRST_RECOVERY_RUNNER or runner in PRE_RECOVERY
            or any(manifest.get(name) == digest for name, (digest, _, _) in ARCHIVED.items()))


# Exact #79 entry point, LF and CRLF respectively. It had no lift switch.
PRE_LIFT_RUNNERS = (
    "3522cc87ed4219865c3cb25c4516ba6b389e45fe2728a705d9ede50c926d4c75",
    "437a6a2549df5b5e9849c10e162129941daed2f12c08306b40bde2ac35c16107",
)


V2_RESEAT_RUNNER = "23933b4ee644768a832f9b8b85e08e7b0a029f0ac9b1b4119d37fa00a9eb396b"
V1_LIFT_RUNNER = "def35d255d6e0afa1aecab45079d7bfe9a2d487af45181b0c0db7e69e8eea3e2"


V3_TRACK_RUNNER = "468bb643bfaa1b89096c5e7d1f3f75248fa03e350ee0c056e605eaf9ff299ad7"
PIXEL_RUNNER = "aff5241369c6726058667edf05174898758f56aeaf19cb01ca8aa6d9aec8b20b"
RETRY_RUNNER = "4725cc0e64266e41648ed7d68cd9f0d5b4b73c210b5628fba6746b904862baff"
BEFORE_TRACKING_MERGE = "3cea5df43157a9a10739f79e8cbf21aba289fec264918ff62ed03b72ad19d30b"
# Before combining these experiments, launchers supported different subsets.
# Reject a missing flag unless that precise launcher predated it.
EARLY_BUILDS = (*PRE_LIFT_RUNNERS, V1_LIFT_RUNNER, V2_RESEAT_RUNNER, V3_TRACK_RUNNER)
PRE_RETRY = (*EARLY_BUILDS, PIXEL_RUNNER)
PRE_MARGIN = (*EARLY_BUILDS, RETRY_RUNNER)
OLD_DWELL = "7f11c346c47977c0e598d03c020ca3fe76a15ea19f82dfa3833b579ff4b0b440"
OLD_REPOSITION = "0201a731f48be375399e71fc9bf8c4fc75ff2189a127ed2d609232f57437ce29"


def sources(manifest,weight,raised=False,legacy=False,*,raise_mm=None,pilot_seed=yaw.SEED,gate_trim=False,recovery=False,refined_handoff=False,model_sha256=None,
            early_lift=False,ridge_reseat=False,ridge_track=False):
    """Require a complete inventory. Return True only for pre-flag archives."""
    pilot_indices(pilot_seed)
    mm = height_mm(raised,raise_mm)
    check_checkpoint(weight, model_sha256, legacy=legacy or _pre_ridge_runner(manifest))
    require(type(gate_trim) is bool and (not gate_trim or (not legacy and mm==3)),"invalid gate trim protocol")
    require(type(recovery) is bool and (not recovery or gate_trim), "invalid recovery protocol")
    require(type(refined_handoff) is bool and (not refined_handoff or recovery), "invalid release protocol")
    require(type(ridge_track) is bool and (not ridge_track or ridge_reseat), "invalid ridge tracking protocol")
    require(type(ridge_reseat) is bool and (not ridge_reseat or early_lift), "invalid ridge reseat protocol")
    require(type(early_lift) is bool and (not early_lift or refined_handoff), "invalid early lift protocol")
    if legacy:
        require(pilot_seed in (9317,9318), "no legacy recording for this seed")
        expected = LEGACY.copy()
        if pilot_seed==9318:
            require(mm==3,"only the 3 mm launch was frozen for pilot 9318")
            expected["run_yaw.py"] = LEGACY_YAW_9318
        if mm:
            expected.pop("run_e.py")
            expected.update(LEGACY_HEIGHTS[mm])
        require(manifest==expected,"unrecognized original pilot manifest")
        return True
    else:
        from .rollout import source_files
        opts = {"recovery": True} if recovery else {}
        if early_lift:
            opts["early_lift"] = True
        if ridge_reseat:
            opts["ridge_reseat"] = True
        if ridge_track:
            opts["ridge_track"] = True
        files = source_files(weight,raise_mm=mm,gate_trim=gate_trim,**opts)
        expected = {p.name:p for p in files}
        pins = {}
        runner = manifest.get("rollout.py")
        if runner in (*PRE_RETRY, RETRY_RUNNER, BEFORE_TRACKING_MERGE):
            require((not early_lift or runner in (V1_LIFT_RUNNER,V2_RESEAT_RUNNER,V3_TRACK_RUNNER))
                    and (not ridge_reseat or runner in (V2_RESEAT_RUNNER,V3_TRACK_RUNNER))
                    and (not ridge_track or runner==V3_TRACK_RUNNER), "unsupported archived runner")
            pins["rollout.py"] = runner
            if recovery and runner in PRE_RETRY:
                pins["grasp_dwell.py"] = OLD_DWELL
            if recovery and runner in PRE_MARGIN:
                pins["side_reposition.py"] = OLD_REPOSITION
        if runner == FIRST_RECOVERY_RUNNER:
            require(recovery and not refined_handoff and pilot_seed in (9318,9321,9322)
                    and manifest.get("side_plan.py")==FIRST_SIDE_PLAN
                    and manifest.get("grasp_dwell.py")==FIRST_DWELL
                    and manifest.get("release_guard.py")==FIRST_RELEASE, "wrong first recovery build")
            pins = {"rollout.py":runner, "release_guard.py":FIRST_RELEASE, "grasp_dwell.py":FIRST_DWELL}
        if runner in PRE_RECOVERY:
            require(not recovery and pilot_seed in PRE_RECOVERY[runner],"wrong pre-recovery launch")
            pins["rollout.py"] = runner
        for name,(digest,seeds,adjusted) in ARCHIVED.items():
            if manifest.get(name)==digest:
                require(not recovery and pilot_seed in seeds and gate_trim==adjusted, "wrong archived seed or trim")
                expected[name] = expected.pop("rollout.py")
                pins = {name:digest, "house_xy_yaw_rollout.py":BASE_YAW}
                if adjusted:
                    pins["gate_adjust.py"] = TRIM_POLICY
                break
        require(len(files)==len(manifest) and expected.keys()==manifest.keys(),"source inventory")
        for name,path in expected.items():
            if name=="side_plan.py" and manifest[name]==FIRST_SIDE_PLAN:
                require(recovery and runner==FIRST_RECOVERY_RUNNER
                        and pilot_seed in (9318,9321,9322), "wrong first recovery build")
                check_source(path, GUARDED_SIDE_PLAN)
            elif name in pins:
                require(manifest[name]==pins[name],"archived source mismatch "+name)
            else:
                check_source(path,manifest[name])
        return bool(pins) and runner not in PRE_RECOVERY and runner!=FIRST_RECOVERY_RUNNER and runner not in (
            *PRE_RETRY, RETRY_RUNNER, BEFORE_TRACKING_MERGE)


def select(ids,subset,*,pilot_seed=yaw.SEED):
    allowed = pilot_indices(pilot_seed)
    require(ids and all(type(i) is int and i in allowed for i in ids) and len(ids)==len(set(ids)),
            "invalid or duplicate episode")
    if subset is None:
        return ids
    require(subset and all(type(i) is int for i in subset) and len(set(subset))==len(subset) and set(subset)<=set(ids),"invalid subset")
    return subset


def batch(root,kind,weight,raised=False,legacy=False,indices=None,*,raise_mm=None,pilot_seed=yaw.SEED,gate_trim=False,recovery=False,refined_handoff=False,model_sha256=None,ridge_extra_drop_mm=0.,retry_ridge=False,pixel_margin=False,
          early_lift=False,ridge_reseat=False,ridge_track=False):
    """Verify a whole launch, or an explicitly requested diagnostic subset."""
    mm = height_mm(raised,raise_mm)
    grasp_dwell.validate_extra_drop(ridge_extra_drop_mm, refined_handoff, retry_ridge)
    require(not legacy or not ridge_extra_drop_mm, "legacy ridge height")
    require(not pixel_margin or (recovery and not legacy), "pixel margin requires recovery")
    trial = load(root/"trial.json")
    require(type(trial["seed"]) is int and trial["seed"]==pilot_seed and trial["kind"]==kind and trial["dt_s"]==1/60 and trial["camera_hz"]==30
            and trial["prefix"]==K and trial["cap"]==1200 and trial["window"]==[K-29,K],"trial protocol")
    if not legacy:
        check_height(trial,mm)
        require(trial["task"]==yaw.paired.TASK and trial["warmup_steps"]==5,"task or warmup")
    expected_pin = check_checkpoint(weight, model_sha256, legacy=legacy)
    require(trial.get("expected_model_sha256", yaw.FROZEN[4][0]) == expected_pin,
            "trial checkpoint pin")
    manifest = trial.get("source_sha256", {})
    pre_ridge = legacy or _pre_ridge_runner(manifest)
    runner = manifest.get("rollout.py")
    pre_retry, pre_margin = runner in PRE_RETRY, runner in PRE_MARGIN
    flags = (early_lift,ridge_reseat,ridge_track)
    _check_lift(trial, "trial", *flags)
    lift_options = {k:True for k,v in zip(("early_lift","ridge_reseat","ridge_track"),flags) if v}
    check_ridge_height(trial, ridge_extra_drop_mm, "trial", pre_ridge=pre_ridge, retry_ridge=retry_ridge, pre_retry=pre_retry)
    _check_pixel_margin(trial, pixel_margin, "trial", archived=pre_ridge or pre_margin)
    require(not pre_ridge or "expected_model_sha256" not in trial, "archived checkpoint pin")
    pin_options = {"model_sha256": model_sha256} if model_sha256 is not None else {}
    archived = sources(manifest,weight,legacy=legacy,raise_mm=mm,pilot_seed=pilot_seed,
                       gate_trim=gate_trim,recovery=recovery,refined_handoff=refined_handoff,**lift_options,**pin_options)
    require(trial.get("recovery",False) is recovery,"trial recovery flag")
    require(trial.get("refined_handoff",False) is refined_handoff,"trial release flag")
    require(not gate_trim or kind=="vision", "trim requires vision")
    require(("gate_trim" not in trial) if archived else trial.get("gate_trim") is gate_trim, "trial trim flag")
    ids = trial["indices"]
    selected = select(ids,indices,pilot_seed=pilot_seed)
    sensor = load(root/"probe.json")
    require(sensor["sensor_names"]==LINKS and sensor["target_names"]==TARGETS,"wrong force sensors")
    for i,binding in enumerate(sensor["pair_column_mapping"]):
        require(sorted(binding)==[j for j in range(len(TARGETS)) if j!=6+i],"wrong force columns")
    require(len(sensor["pair_column_mapping"])==len(LINKS),"incomplete force map")
    complete = (root/"summary.json").exists()
    if complete:
        summary = load(root/"summary.json")
        require(summary.get("recovery",False) is recovery,"summary recovery flag")
        require(summary.get("refined_handoff",False) is refined_handoff,"summary release flag")
        _check_lift(summary, "summary", *flags)
        check_ridge_height(summary, ridge_extra_drop_mm, "summary", pre_ridge=pre_ridge, retry_ridge=retry_ridge, pre_retry=pre_retry)
        _check_pixel_margin(summary, pixel_margin, "summary", archived=pre_ridge or pre_margin)
        require(("gate_trim" not in summary) if archived else summary.get("gate_trim") is gate_trim,
                "summary trim flag")
        if not legacy:
            check_height(summary,mm)
        require(summary["indices"]==ids and summary["kind"]==kind and summary["aa"]==2
                and type(summary["seed"]) is int and summary["seed"]==pilot_seed
                and summary["physics_dt_s"]==1/60 and summary["protocol_sha256"]==yaw.replay.digest(root/"trial.json"),
                "batch summary")
        for name in ("success","startup"):
            key = name+"_source_sha256"
            if legacy:
                require(summary[key]==LEGACY_SCENE[name],name+" source")
            else:
                check_source(shared.SIM/(name+".py"),summary[key])
        episodes = summary["episodes"]
        require([a["index"] for a in episodes]==ids,"missing or repeated episode")
        for row in episodes:
            _check_lift(row, "batch episode", *flags, episode=True)
            check_ridge_height(row, ridge_extra_drop_mm, "batch episode", pre_ridge=pre_ridge, retry_ridge=retry_ridge, pre_retry=pre_retry)
            _check_pixel_margin(row, pixel_margin, "batch episode", archived=pre_ridge or pre_margin)
            if row["index"] in selected:
                require(load(root/f"ep{row['index']:03d}/summary.json")==row,"episode differs from batch")
    else:
        require(indices is not None,"missing batch summary, supply --indices for partial diagnostics")
    model = load_side_model(weight)
    rows = []
    for i in selected:
        try:
            result = audit(root/f"ep{i:03d}",i,kind,model,legacy=legacy,raise_mm=mm,pilot_seed=pilot_seed,
                           gate_trim=gate_trim,recovery=recovery,refined_handoff=refined_handoff,pixel_margin=pixel_margin,
                           ridge_extra_drop_mm=ridge_extra_drop_mm, pre_ridge=pre_ridge, retry_ridge=retry_ridge,
                           **({"pre_retry":True} if pre_retry else {}), **({"pre_margin":True} if pre_margin else {}),
                           **lift_options)
        except Exception as exc:
            raise ValueError(f"{kind} ep{i:03d}: {exc}") from exc
        result.update(legacy=int(legacy),gate_trim=int(gate_trim),complete_launch=int(complete and len(selected)==len(ids)))
        rows.append(result)
    return rows


def build_parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--kind",choices=("known","vision","hold"),required=True)
    p.add_argument("--model-dir",type=Path,required=True)
    add_checkpoint_argument(p)
    add_grasp_height_argument(p)
    add_height_arguments(p)
    add_pilot_argument(p)
    p.add_argument("--legacy",action="store_true",help="Require the pinned original launcher and source hashes")
    p.add_argument("--indices",type=int,nargs="+",help="Explicit development subset, permits incomplete launches")
    p.add_argument("--out",type=Path,required=True)
    return p


def main():
    args = build_parser().parse_args()
    require(not args.out.exists(),"fresh output required")
    pin_options = {"model_sha256": args.model_sha256} if args.model_sha256 is not None else {}
    if args.retry_ridge:
        pin_options["retry_ridge"] = True
    if args.pixel_margin:
        pin_options["pixel_margin"] = True
    if args.ridge_extra_drop_mm:
        pin_options["ridge_extra_drop_mm"] = args.ridge_extra_drop_mm
    for key in ("early_lift","ridge_reseat","ridge_track"):
        if getattr(args,key):
            pin_options[key] = True
    rows = batch(args.root,args.kind,args.model_dir/"model.npz",args.raise_push,args.legacy,args.indices,
                 raise_mm=args.raise_mm,pilot_seed=args.pilot_seed,gate_trim=args.gate_trim,recovery=args.recovery,
                 refined_handoff=args.refined_handoff,**pin_options)
    with args.out.open("x",encoding="utf-8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    fields = ("plan_ok","pushed","ever_righted","righted_at_440","phase1_unsafe","clean_push_righted",
              "executed","stacked","supported_30")
    print(args.kind,len(rows),"episodes", {k:sum(r[k] for r in rows) for k in fields},
          "complete launch" if rows[0]["complete_launch"] else "partial diagnostics")


if __name__=="__main__":
    main()
