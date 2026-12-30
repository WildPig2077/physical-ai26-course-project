"""Run the E development cases with an upright bridge and a roof on a triangle end.

Five warm-up ticks precede a 440-step nudge or stationary control. At most
760 more ticks of upright v4 fit in the same episode. Object GT scores the
first stage. The fresh image and contact vetoes determine the handoff.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import traceback

import numpy as np

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.diagnostics import house_xy_yaw_rollout as yaw, house_yaw_commands
from scripts.diagnostics.house_righting import gate_adjust as trim, gate_lead, side_plan, side_reposition
from scripts.diagnostics.house_righting import grasp_dwell, place_trim, release_guard
from scripts.diagnostics.house_righting import controller as tracking, geometry, push as up, raised_push
from scripts.diagnostics.house_righting import early_lift as lift, ridge_reseat as reseat, ridge_track as track, vision as fallen_vision
from scripts.diagnostics import house_visual_contact as probe
reset, visual, paired, digest = yaw.reset, yaw.visual, yaw.paired, yaw.replay.digest
PREFIX, WINDOW, CAP = 440, 30, 1200
SAVE = {0, 174, 204, 236, 270, 440, 662, 1081}


def model_sha256_arg(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Expected a lowercase 64-character SHA-256 checkpoint pin")
    return value


def add_checkpoint_argument(parser):
    parser.add_argument("--model-sha256", type=model_sha256_arg,
                        help="Explicit pin for a rebuilt v4; omit to require the historical frozen checkpoint")


def add_grasp_height_argument(parser):
    parser.add_argument("--retry-ridge", action="store_true",
                        help="Continue the three-point ridge search if depth or preclose fails.")
    parser.add_argument("--ridge-extra-drop-mm", type=float, choices=(0., 2., 4.), default=0.,
                        help="Opt-in lowered-grasp height probe after the original candidate wins; requires refined handoff")


def check_checkpoint(weight, model_sha256=None, *, legacy=False):
    historical = yaw.FROZEN[4][0]
    expected = historical if model_sha256 is None else model_sha256_arg(model_sha256)
    check(not legacy or expected == historical, "legacy archives require the historical checkpoint")
    check(weight.name == "model.npz" and digest(weight) == expected, "Wrong checkpoint")
    return expected


def load_side_model(weight):
    model = yaw.student.VisualIL(weight, expected_version=4).model
    check(model["grip"].shape == (775,) and np.array_equal(model["events"], [215, 640]),
          "Side recovery requires 775 rows and close/release at 215/640")
    return model


def predict(rgb, cam):
    return yaw.native(fallen_vision.estimate(rgb, **{k:cam[k] for k in ("pos_m","quat_wxyz","intrinsics")}))

def add_height_arguments(parser):
    parser.add_argument("--ridge-track", action="store_true",
                        help="Use bounded common joint feedback for off-pad --ridge-reseat attempts")
    parser.add_argument("--ridge-reseat", action="store_true",
                        help="At a flat sliding ridge, replace --early-lift with a centred second stroke")
    parser.add_argument("--early-lift", action="store_true",
                        help="Optional visual pad lift at step 236 during a single push; requires --refined-handoff")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--raise-push", action="store_true", help="Alias for --raise-mm 2")
    options.add_argument("--raise-mm", type=int, choices=(0, 2, 3, 4),
                         help="Vertical target offset during the nudge, in mm (default 0)")
    parser.add_argument("--gate-trim", action="store_true",
                        help="One bounded J1/J3 correction while waiting for the gate (vision, +3 mm)")
    parser.add_argument("--refined-handoff", action="store_true",
                        help="With --recovery, refine pre-grasp clearance and release after lateral braking")
    parser.add_argument("--recovery", action="store_true",
                        help="Use the development recovery controller with --gate-trim, --kind vision and --raise-mm 3")
    parser.add_argument("--pixel-margin", action="store_true",
                        help="With --recovery, try a checked slide if contour residuals consume the tilted sweep margin")


def height_mm(raise_push=False, raise_mm=None):
    """Resolve the original boolean flag or an explicit integer offset."""
    if type(raise_push) is not bool or (raise_push and raise_mm is not None):
        raise ValueError("Select either --raise-push or --raise-mm")
    if raise_mm is None:
        return 2 if raise_push else 0
    if type(raise_mm) is not int or raise_mm not in (0, 2, 3, 4):
        raise ValueError("Invalid push height offset")
    return raise_mm


def prepare(kind, q0, rgb, cam, spec, *, raise_push=False, raise_mm=None, recovery=False):
    mm = height_mm(raise_push, raise_mm)
    if kind == "known":
        fm, _, r, g, roll = spec
        pose = dict(red_xy=fm["red_center_xy_m"],red_yaw_deg=r,roll_deg=roll,
                    green_xy=fm["green_center_xy_m"],green_yaw_deg=g,ok=True,reason="setpoint")
    elif kind=="hold":
        return {}, {}, dict(ok=False,violations=["stationary_control"])
    else:
        pose = predict(rgb,cam)
    if not pose["ok"]:
        return pose,{},dict(ok=False,violations=[pose["reason"]])
    try:
        kwargs = {k:pose[k] for k in ("red_xy","red_yaw_deg","roll_deg","green_xy","green_yaw_deg")}
        planner = side_plan if recovery else raised_push
        paths,plan = planner.path(q0, **kwargs, raise_mm=mm) if mm else up.path(q0, **kwargs)
        return pose,paths,plan
    except ValueError as exc:
        return pose,{},dict(ok=False,violations=["ik_rejected"],error=str(exc))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def save(path, value):
    with path.open("x", encoding="utf-8") as fp:
        json.dump(yaw.native(value), fp, indent=2, allow_nan=False)
        fp.write("\n")


def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def righted(t):
    """Final 30 pre-intervention samples, inclusive. Step zero is the post-warmup state."""
    w = slice(PREFIX-WINDOW+1, PREFIX+1)
    c = t["contacts"][w]
    check(c.shape == (30, 7), "Incomplete recovery window")
    flags = dict(red_upright=t["red_tilt_deg"][w] <= 10, green_upright=t["green_tilt_deg"][w] <= 10,
        red_still=t["red_speed_m_s"][w] < .015, green_still=t["green_speed_m_s"][w] < .015,
        bridge_load=c[:,1] > 0, roof_load=c[:,2] > 0,
        separate=(c[:,0]==0) & (t["roof_bridge_norm_N"][w]==0),
        clear_fingers=(c[:,3:6]==0).all(axis=1))
    qualifying = np.logical_and.reduce(list(flags.values()))
    return dict(passed=bool(qualifying.all()), valid_steps=int(qualifying.sum()),
        qualifying_steps={k:int(v.sum()) for k,v in flags.items()},
        first_step=PREFIX-WINDOW+1, last_step=PREFIX, red_tilt_deg=float(t["red_tilt_deg"][PREFIX]),
        green_tilt_deg=float(t["green_tilt_deg"][PREFIX]),
        median_red_table_N=float(np.median(c[:,2])), median_green_table_N=float(np.median(c[:,1])),
        peak_red_speed_mm_s=float(t["red_speed_m_s"][w].max()*1000),
        peak_green_speed_mm_s=float(t["green_speed_m_s"][w].max()*1000))


def contacts_summary(t, last):
    pair=np.linalg.norm(t["pair_N"][1:last+1], axis=-1)
    touch=t["contacts"][1:last+1]
    detail={}
    for name in ("panda_leftfinger","panda_rightfinger","panda_hand"):
        i=list(t["sensor_names"]).index(name)
        detail[name]={}
        for col in ("table","red_block","green_block"):
            j=list(t["target_names"]).index(col)
            f=pair[:,i,j]
            detail[name][col]=dict(peak_N=float(f.max()),n=int(np.count_nonzero(f)),first=yaw.replay.first(f>0))
    return dict(links=detail, wall_peak_N=float(touch[:,6].max()), wall_steps=int(np.count_nonzero(touch[:,6])),
                first_wall=yaw.replay.first(touch[:,6]>0), max_arm_table_N=float(pair[:,:,0].max()),
                first_upright=yaw.replay.first(t["red_tilt_deg"][1:last+1]<=10),
                min_red_tilt_deg=float(t["red_tilt_deg"][1:last+1].min()))


class WarmContacts:
    def __init__(self, instruments):
        self.instruments=instruments
        self.views=instruments.original.views
        self.samples=[]

    def sample(self):
        data=self.instruments.sample()
        self.samples.append(data)
        return data["contacts"][None]


def trial(env, folder, kind, startup, success, instruments, model, spec, index, *,
          raise_push=False, raise_mm=None, gate_trim=False, recovery=False, refined_handoff=False,
          ridge_extra_drop_mm=0., retry_ridge=False, pixel_margin=False,
          early_lift=False, ridge_reseat=False, ridge_track=False):
    import torch
    from PIL import Image
    mm = height_mm(raise_push, raise_mm)
    grasp_dwell.validate_extra_drop(ridge_extra_drop_mm, refined_handoff, retry_ridge)
    check(not recovery or gate_trim, "Recovery requires --gate-trim")
    check(type(pixel_margin) is bool and (not pixel_margin or recovery), "Pixel margin requires --recovery")
    check(not refined_handoff or recovery, "Refined handoff requires --recovery")
    check(not ridge_track or ridge_reseat, "Ridge tracking requires --ridge-reseat")
    check(not ridge_reseat or early_lift, "Ridge reseat requires --early-lift")
    check(not early_lift or refined_handoff, "Early lift requires --refined-handoff")
    check(not gate_trim or (kind=="vision" and mm==3), "Gate trim requires vision and +3 mm")
    folder.mkdir()
    constants=dict(green_block=(success.GREEN_CENTER_IN_ROOT,success.GREEN_SPAN_AXIS_R,0.),
                   red_block=(success.RED_CENTER_IN_ROOT,success.RED_LONG_BASE_AXIS_R,
                              success.RED_HALF_WIDTH_M-success.RED_HALF_HEIGHT_M))
    warm=WarmContacts(instruments)
    scene=reset.run_case(env,spec,index,folder,warm,startup,constants)
    start=scene["state"]
    check(len(warm.samples)==5 and start["warmup_steps"]==5 and not scene.get("hold"), "Incomplete common start")
    save(folder/"reset.json",scene)

    first = paired._rgb(env.scene["front"])
    check(sha(first)==scene["cameras"]["front"]["rgb_sha256"],"Unexpected start RGB")
    pose,paths,details = prepare(kind, start["joint_pos"], first, scene["cameras"]["front"], spec,
                                 raise_mm=mm, recovery=recovery)
    hold=np.repeat(startup.home_action(env).cpu().numpy(),PREFIX,axis=0)
    row=dict(kind=kind,index=index,seed=start["seed"],input=pose,plan=details,gate={},frame_sha256={},
             raise_push=bool(mm),raise_mm=mm,ridge_extra_drop_mm=ridge_extra_drop_mm,retry_ridge=retry_ridge,
             pixel_margin=pixel_margin,reset_sha256=digest(folder/"reset.json"),initial_state_sha256=yaw.evidence.fingerprint(start),
             planned_followup=False,executed_followup=False,stacked=False)
    if recovery:
        row["recovery"] = True
        row["refined_handoff"] = refined_handoff
    if early_lift:
        row["early_lift"] = lift.skipped()
    if ridge_reseat:
        row["ridge_reseat"] = True
    if ridge_track:
        row["ridge_track"] = True
    geometry_fn = side_plan.geometry if recovery else up.geometry
    corrector = gate_lead if recovery else trim
    success.reset_stability_counter(env)
    samples,actions=[],[]
    def snap(metrics):
        step=len(actions)
        sample=paired._sample(env, metrics)
        sample.update(instruments.sample())
        sample["roof_bridge_norm_N"]=warm.views[0][0].get_contact_force_matrix(dt=env.physics_dt)[0,0].norm().clone()
        sample["link_pos_m"]=(env.scene["robot"].data.body_pos_w[0]-env.scene.env_origins[0]).clone()
        sample["link_quat_wxyz"]=env.scene["robot"].data.body_quat_w[0].clone()
        sample["tcp_pos_m"]=(env.scene["ee_frame"].data.target_pos_w[0]-env.scene.env_origins[0]).clone()
        for color in ("red","green"):
            obj=env.scene[color+"_block"].data
            sample[color+"_omega_rad_s"]=obj.root_ang_vel_w[0].clone()
            sample[color+"_lin_m_s"]=obj.root_lin_vel_w[0].clone()
            sample[color+"_center_m"]=(metrics[color+"_center_w"][0]-env.scene.env_origins[0]).clone()
        samples.append(sample)

        if step in SAVE or step==CAP:
            for cam in yaw.evidence.CAMERAS:
                rgb=paired._rgb(env.scene[cam])
                name=f"step{step:04d}-{cam}"
                row["frame_sha256"][name]=sha(rgb)
                Image.fromarray(rgb).save(folder/(name+".png"))

    def step(cmd):
        act=cmd.clone()
        _,_,done,timed,_=env.step(act[None].clone())
        check(not bool((done|timed)[0]),"Unexpected automatic reset")
        actions.append(act)
        reached=bool(success.update_house_stability(env,settle_steps=WINDOW)[0])
        check(not bool(env._house_assembly_measurement_invalid[0]),"Missing pose or speed")
        snap(env._house_assembly_metrics)
        return reached

    heights=[]
    targets=[]
    followup=np.empty((0,8),np.float32)

    snap(success.house_stack_metrics(env))
    for cam in yaw.evidence.CAMERAS:
        check(row["frame_sha256"]["step0000-"+cam]==scene["cameras"][cam]["rgb_sha256"],"Start image mismatch")
    q0=start["joint_pos"]
    controller=tracking.Controller(q0)
    if paths:
        heights.append(geometry_fn(q0,details)[0])
    moving=bool(kind!="hold" and details["ok"])
    alarm=[]
    def advance(ref, correction=None):
        sample=samples[-1]
        q9=sample["joint_pos"].cpu().numpy().copy()
        v9=sample["joint_vel"].cpu().numpy().copy()
        previous_ref=controller.ref
        cmd=controller.update(ref,q9,v9) if moving else hold[len(actions)]
        if ridge_track and moving and not alarm and track.START <= len(actions) <= track.END:
            cmd = track.adjust(cmd, previous_ref, ref, q9, v9, len(actions), row["early_lift"])
            previous = actions[-1][:7].cpu().numpy()
            check((abs(cmd[:7]-previous)*60 <= up.p.LIMIT).all(), "Ridge command rate")
        if correction:
            cmd = corrector.adjust(cmd, correction, len(actions))
        if gate_trim and moving and trim.START <= len(actions) <= up.GATE_END:
            previous = actions[-1][:7].cpu().numpy()
            check((abs(cmd[:7]-previous)*60 <= up.p.LIMIT).all(), "Joint command rate")
        check(not step(torch.as_tensor(cmd,device=env.device)), "Unexpected stack during righting window")
        targets.append(np.array(ref))
        if paths:
            heights.append(geometry_fn(samples[-1]["joint_pos"].cpu().numpy(),details)[0])
        f=samples[-1]["contacts"].tolist()
        check(all(s[0]==0 for s in instruments.order), "Unexpected table channel")
        robot_table=samples[-1]["pair_raw_N"][:,0,:].norm(dim=-1).max().item()
        if f[6]>0 or robot_table>0 or (not row.get("push_started") and max(f[3:6])>0):
            alarm.append([len(actions),float(f[6]),robot_table,float(max(f[3:6]))])
    row["push_started"]=False
    if gate_trim:
        row["gate_trim"] = {}
    camera = scene["cameras"]["front"] if pixel_margin else None
    prepared = side_reposition.prepare(q0, pose, details, camera=camera) if recovery else None
    if prepared is not None:
        def observe(i):
            s = samples[i]
            raw = s["pair_raw_N"].cpu().numpy()[None]
            forces = np.linalg.norm(instruments.normalize(raw)[0], axis=-1)
            return (s["joint_pos"].cpu().numpy(), s["joint_vel"].cpu().numpy(),
                    forces, s["contacts"][3:7].cpu().numpy())

        def issue(cmd):
            check(not step(torch.as_tensor(cmd, device=env.device)), "Unexpected stack in prefix")

        def recheck():
            check(len(actions) == 252, "Wrong second image time")
            rgb = paired._rgb(env.scene["front"])
            cams = row["recheck_cameras"] = paired._first_frames(env, folder, 252)
            check(cams["front"]["frame"] == 127 and sha(rgb) == cams["front"]["rgb_sha256"],
                  "Missing raised-hand observation")
            return predict(rgb, cams["front"])

        info, targets, heights = side_reposition.run(
            q0, pose, details, prepared, controller, observe, issue, recheck, camera=camera)
        row.update(info)
        moving, alarm = row["plan"]["ok"], row["alarms"]
    elif moving:
        for target in paths["approach"]:
            advance(target)
        if gate_trim and not up.gate(heights) and not alarm:
            check(len(actions)==trim.START, "Unexpected gate start")
            lead = {"qd": samples[-1]["joint_vel"].cpu().numpy()} if recovery else {}
            row["gate_trim"] = corrector.pulse(samples[-1]["joint_pos"].cpu().numpy(),
                                               paths["approach"][-1], pose, **lead)
        while len(actions)<up.GATE_END and not up.gate(heights) and not alarm:
            advance(paths["approach"][-1], row.get("gate_trim"))
        row["gate"]=dict(step=len(actions),last_four_mm=heights[-4:],alarm=alarm.copy(),
                         passed=up.gate(heights) and not alarm)
        print("GATE",row["gate"],flush=True)
        if row["gate"]["passed"]:
            row["push_started"]=True
            stroke, leave = paths["push"], paths["exit"]
            for j in range(len(stroke)):
                if early_lift and len(actions) == lift.STEP:
                    image236 = paired._rgb(env.scene["front"])
                    check(sha(image236) == row["frame_sha256"]["step0236-front"], "Changed step 236 RGB")
                    if alarm:
                        row["early_lift"] = dict(applied=False, reason="alarm")
                    else:
                        stroke, leave, row["early_lift"] = (track if ridge_track else reseat if ridge_reseat else lift).choose(
                            stroke, leave, j, samples[-1]["joint_pos"].cpu().numpy(),
                            details, pose, image236, scene["cameras"]["front"])
                    print("EARLY_LIFT",row["early_lift"],flush=True)
                advance(stroke[j])
        else:
            leave=paths["cancel"]
        for target in leave:
            advance(target)
        while len(actions)<PREFIX:
            advance(leave[-1])
    else:
        for target in hold:
            advance(target[:7])
    check(len(actions)==PREFIX,"Unexpected stage duration")
    prefix=torch.stack(actions).cpu().numpy()
    row.update(alarms=alarm,command_sha256=sha(prefix),rate_limited_steps=controller.clips)
    print("TRACKING",kind,len(actions),"alarms",alarm[:5],"rate clips",controller.clips,flush=True)
    early=paired._trace(samples,actions)
    row["righting"]=righted(early)
    save(folder/"righting.json",row["righting"])
    print(kind,"RIGHTING",row["righting"],flush=True)
    image=paired._rgb(env.scene["front"])
    cameras=paired._first_frames(env,folder,PREFIX)
    check(cameras["front"]["frame"]==1+PREFIX//2 and sha(image)==cameras["front"]["rgb_sha256"],
          "Did not observe the fresh handoff image")
    row.update(new_cameras=cameras,after=predict(image,cameras["front"]))
    if moving and row["after"]["reason"]=="upright_more_likely" and row["push_started"] and not alarm:
        # Estimate the standing geometry afresh. Recovery may consult the last
        # observed resting axis to disambiguate an occluded front contour.
        row.update(planned_followup=True)
        try:
            if recovery:
                pose,commands,meta,row["grasp_guard"] = grasp_dwell.plan(
                    model, early["joint_pos"][-1], image, cameras["front"], grasp_dwell.reference(row),
                    refine=refined_handoff,
                    **({"retry_ridge": True} if retry_ridge else {}),
                    **({"extra_drop_mm": ridge_extra_drop_mm} if ridge_extra_drop_mm else {}))
            else:
                pose=yaw.from_image(image,cameras["front"],visible=False)
                commands,meta=yaw.make_plan(house_yaw_commands.plan,model,early["joint_pos"][-1],pose)
            row.update(pose_input=pose, followup_plan=meta)
            if commands is None or not meta.get("ok") or meta.get("violations"):
                row["termination"]="followup_plan_rejected"
            else:
                followup=commands
        except Exception as exc:
            row["termination"]="followup_planning_error"
            row["planning_error"]=f"{type(exc).__name__}: {exc}"
        if len(followup):
            row.update(executed_followup=True,termination="stack_timeout")
            upright_commands=torch.as_tensor(followup,device=env.device)
            for i in range(CAP-PREFIX):
                if recovery and i == place_trim.DECIDE:
                    check(len(samples)==PREFIX+i+1, "Unexpected placement observation")
                    followup, row["place_trim"] = place_trim.adjust(
                        followup, samples[PREFIX+place_trim.EARLY]["joint_pos"].cpu().numpy(),
                        samples[-1]["joint_pos"].cpu().numpy())
                    upright_commands = torch.as_tensor(followup,device=env.device)
                if recovery and i == release_guard.DECIDE:
                    check(len(samples)==PREFIX+i+1, "Unexpected release observation")
                    pickup = np.stack([samples[PREFIX+j]["joint_pos"].cpu().numpy()
                                       for j in range(release_guard.FIRST,release_guard.LAST+1)])
                    followup, row["place_delay"] = release_guard.adjust(
                        followup, pickup, samples[PREFIX+release_guard.EARLY]["joint_pos"].cpu().numpy(),
                        samples[-1]["joint_pos"].cpu().numpy(), trim_applied=row["place_trim"]["applied"],
                        micro=refined_handoff)
                    upright_commands = torch.as_tensor(followup,device=env.device)
                if step(upright_commands[min(i,len(upright_commands)-1)]):
                    row.update(stacked=True,termination="sustained_stack")
                    break
    else:
        row["termination"]="control_complete" if kind=="hold" else ("plan_rejected" if not moving else "no_visual_handoff")

    trace=paired._trace(samples,actions)
    trace["pair_N"]=instruments.normalize(trace.pop("pair_raw_N"))
    trace["warmup_pair_N"]=instruments.normalize(torch.stack(
        [w["pair_raw_N"] for w in warm.samples]).cpu().numpy())
    trace["warmup_contacts"]=np.array(scene["forces_N"],dtype=np.float32)[:,:7]
    trace.update(measured_finger_mm=np.asarray(heights),nominal_arm=np.array(targets),contact_order=np.array(yaw.replay.CONTACTS),sensor_names=np.array(instruments.names),
        target_names=np.array(instruments.labels),camera_order=np.array(yaw.evidence.CAMERAS),
        step_dt_s=env.step_dt,case_seed=start["seed"],commands=prefix,followup=followup)
    with (folder/"trace.npz").open("xb") as fp:
        np.savez_compressed(fp,**trace)
    row.update(steps=len(actions),trace_sha256=digest(folder/"trace.npz"),
        initial_contacts=contacts_summary(trace,PREFIX),full_contacts=contacts_summary(trace,len(actions)),
        support=visual.contact_report(trace["contacts"],trace["warmup_contacts"],row["stacked"]),
        final_pair_error_mm=float(1000*trace["planar_error_m"][-1]),final_yaw_error_deg=float(trace["yaw_align_deg"][-1]))
    save(folder/"summary.json",row)
    print(kind,"DONE",row["steps"],row["termination"],row["initial_contacts"],flush=True)
    return row


def source_files(model_file, raise_push=False, *, raise_mm=None, gate_trim=False, recovery=False, early_lift=False, ridge_reseat=False, ridge_track=False):
    """List the public program, scene, task, and model files used by this run."""
    here = Path(__file__).resolve()
    simulator = Path(yaw.__file__).resolve().parents[2]/"packages"/"simulator"
    src = simulator/"src"/"simulator"
    tasks = src/"tasks"
    room = simulator/"assets"/"scenes"/"living_room"
    modules = [up, tracking, geometry, fallen_vision, fallen_vision.visible, yaw, reset,
               reset.pilot, reset.replay, yaw.replay, yaw.ik, yaw.student, yaw.evidence,
               yaw.evidence.t039, house_yaw_commands, paired, visual, probe, yaw.vision]
    if height_mm(raise_push, raise_mm):
        modules.append(raised_push)
    if gate_trim:
        modules.append(trim)
    if recovery:
        check(gate_trim and raise_mm==3, "Invalid recovery protocol")
        modules.extend((gate_lead, side_plan, side_reposition, grasp_dwell.base,
                        grasp_dwell, place_trim, release_guard))
    if early_lift:
        check(recovery, "Early lift requires recovery")
        modules.extend((lift, lift.roof_observer))
    if ridge_reseat:
        check(early_lift, "Ridge reseat requires --early-lift")
        modules.append(reseat)
    if ridge_track:
        check(ridge_reseat, "Ridge tracking requires --ridge-reseat")
        modules.append(track)
    return (here, *(Path(m.__file__) for m in modules), Path(model_file),
            tasks/"house_assembly"/"startup.py", tasks/"house_assembly"/"success.py",
            tasks/"house_assembly"/"house_assembly_env_cfg.py",
            tasks/"template"/"single_arm_franka_cfg.py", src/"assets"/"scenes"/"living_room.py",
            room/"nycu_light_collider_wooden.usd", room.parent/"table_0000"/"table_0000.usd",
            room/"objects"/"Bridge"/"BridgeCompound.usda", room/"objects"/"Triangle"/"Triangle.usd")


PILOT_SEEDS = (9317, 9318, 9321, 9322, 9323)


def add_pilot_argument(parser):
    parser.add_argument("--pilot-seed", type=int, choices=PILOT_SEEDS, default=yaw.SEED,
                        help="Development families (default 9317). Calibration 54/55 requires 9317.")


def pilot_indices(pilot_seed):
    check(type(pilot_seed) is int and pilot_seed in PILOT_SEEDS, "Invalid pilot seed")
    return range(54 if pilot_seed==9317 else 56, 80)


def case_specs(indices, *, pilot_seed=yaw.SEED):
    """E keeps the two side-sweep rolls and skips the 120-step reset-only hold."""
    allowed = pilot_indices(pilot_seed)
    check(len(indices)>0 and len(set(indices))==len(indices) and
          all(type(i) is int and i in allowed for i in indices), "Bad index")
    cases=list(reset.cases(pilot_seed, side_sweep=True))
    return {index:(cases[index][0],"E",*cases[index][2:]) for index in indices}


def build_parser():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir",type=Path,required=True,help="Folder containing the frozen v4 model.npz")
    add_checkpoint_argument(parser)
    add_grasp_height_argument(parser)
    parser.add_argument("--out-dir",type=Path,required=True,help="New directory for this run")
    parser.add_argument("--indices",type=int,nargs="+",default=list(range(56,80)),
                        help="E indices 56 to 79 by default. 54 and 55 are separate calibration cases.")
    parser.add_argument("--kind",choices=("known","vision","hold"),required=True)
    add_height_arguments(parser)
    add_pilot_argument(parser)
    return parser


def main():
    parser=build_parser()
    from isaaclab.app import AppLauncher
    AppLauncher.add_app_launcher_args(parser)
    args=parser.parse_args()
    out=args.out_dir.resolve()
    check(args.headless and args.enable_cameras and not out.exists(), "Fresh headless run with cameras required")
    cases=case_specs(args.indices,pilot_seed=args.pilot_seed)
    model_file=args.model_dir/"model.npz"
    check_checkpoint(model_file, args.model_sha256)
    model=load_side_model(model_file)
    mm=height_mm(args.raise_push, args.raise_mm)
    check(not args.gate_trim or (args.kind=="vision" and mm==3), "Gate trim requires vision and +3 mm")
    check(not args.recovery or args.gate_trim, "Recovery requires --gate-trim")
    check(not args.pixel_margin or args.recovery, "Pixel margin requires --recovery")
    check(not args.refined_handoff or args.recovery, "Refined handoff requires --recovery")
    grasp_dwell.validate_extra_drop(args.ridge_extra_drop_mm, args.refined_handoff, args.retry_ridge)
    check(not args.early_lift or args.refined_handoff, "Early lift requires --refined-handoff")
    lift_options = {key:True for key in ("early_lift","ridge_reseat","ridge_track") if getattr(args,key)}
    sources=source_files(model_file, raise_mm=mm, gate_trim=args.gate_trim, recovery=args.recovery, **lift_options)
    check(len({p.name for p in sources})==len(sources), "Ambiguous source filenames")
    hashes={p.name:digest(p) for p in sources}
    out.mkdir(parents=True)
    trial_manifest=dict(scope="Development E. Pose estimates for the handoff use fresh front RGB.",
        kind=args.kind,indices=args.indices,seed=args.pilot_seed,dt_s=1/60,camera_hz=30,
        raise_push=bool(mm),raise_mm=mm,gate_trim=args.gate_trim,recovery=args.recovery,
        refined_handoff=args.refined_handoff,ridge_extra_drop_mm=args.ridge_extra_drop_mm,retry_ridge=args.retry_ridge,
        task=paired.TASK,warmup_steps=5,pixel_margin=args.pixel_margin,**lift_options,
        prefix=PREFIX,cap=CAP,window=[PREFIX-WINDOW+1,PREFIX],source_sha256=hashes)
    if args.model_sha256 is not None:
        trial_manifest["expected_model_sha256"] = args.model_sha256
    save(out/"trial.json", trial_manifest)
    launcher=AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import torch
        import simulator.tasks  # noqa: F401  # register the task
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success
        cfg=parse_env_cfg(paired.TASK,device=args.device,num_envs=1)
        cfg.seed=args.pilot_seed
        cfg.use_joint_position_actions()
        cfg.recorders=None
        cfg.terminations.success=cfg.terminations.time_out=None
        for name in (*yaw.replay.BLOCKS,"robot"):
            getattr(cfg.scene,name).spawn.activate_contact_sensors=True
        for name in yaw.evidence.CAMERAS:
            camera=getattr(cfg.scene,name)
            camera.update_latest_camera_pose=True
            camera.data_types=[*camera.data_types,reset.INSTANCE]
            camera.colorize_instance_id_segmentation=False
        env=gym.make(paired.TASK,cfg=cfg).unwrapped
        try:
            check(env.step_dt==env.physics_dt==1/60,"Unexpected physical clock")
            env.reset(seed=args.pilot_seed)
            instruments=probe.Forces(env,reset.replay.Contacts(env))
            save(out/"probe.json",instruments.metadata)
            with torch.no_grad():
                rows=[]
                for index in args.indices:
                    result=trial(env,out/f"ep{index:03d}",args.kind,startup,success,instruments,model,
                                 cases[index],index,raise_mm=mm,gate_trim=args.gate_trim,recovery=args.recovery,
                                 refined_handoff=args.refined_handoff,
                                 ridge_extra_drop_mm=args.ridge_extra_drop_mm,retry_ridge=args.retry_ridge,
                                 pixel_margin=args.pixel_margin,**lift_options)
                    rows.append(result)
                    print("EROW",args.kind,index,result["plan"]["ok"],result["push_started"],
                          result["righting"]["passed"],result["termination"],result["steps"],flush=True)
                    with (out/"episodes.jsonl").open("a",encoding="utf8") as log:
                        print(json.dumps(yaw.native(result),allow_nan=False),file=log)
            save(out/"summary.json",dict(episodes=rows,seed=args.pilot_seed,kind=args.kind,indices=args.indices,physics_dt_s=env.physics_dt,
                raise_push=bool(mm),raise_mm=mm,gate_trim=args.gate_trim,recovery=args.recovery,
                refined_handoff=args.refined_handoff,ridge_extra_drop_mm=args.ridge_extra_drop_mm,retry_ridge=args.retry_ridge,
                pixel_margin=args.pixel_margin,**lift_options,aa=env.sim.get_setting("/rtx/post/aa/op"),success_source_sha256=digest(Path(success.__file__)),
                startup_source_sha256=digest(Path(startup.__file__)),protocol_sha256=digest(out/"trial.json")))
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__=="__main__":
    main()
