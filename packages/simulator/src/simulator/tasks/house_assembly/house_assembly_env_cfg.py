"""Advanced Level task: House Assembly (stack red triangle roof onto flat-top green bridge)."""

from __future__ import annotations

import math

import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
from isaaclab.managers import SceneEntityCfg
from isaaclab.managers import TerminationTermCfg as DoneTerm
from isaaclab.sim.schemas import MassPropertiesCfg
from isaaclab.utils import configclass

from leisaac.utils.domain_randomization import domain_randomization
from leisaac.utils.general_assets import parse_usd_and_create_subassets
from simulator import ASSETS_ROOT
from simulator.assets.scenes.living_room import LIVING_ROOM_CFG, LIVING_ROOM_USD_PATH
from simulator.tasks.house_assembly.startup import HOME_J2_RAD
from simulator.tasks.house_assembly.success import (
    DEFAULT_SETTLE_STEPS,
    GREEN_FLAT_TOP_ROT_WXYZ,
    MAX_SETTLE_LIN_SPEED_M_S,
    MAX_TILT_DEG,
    MAX_YAW_ALIGN_DEG,
    MIN_EE_CLEARANCE_ABOVE_ROOF_M,
    MIN_FINGER_OPEN_SUM_M,
    RED_FLAT_BASE_ROT_WXYZ,
    SPAN_TOLERANCE_M,
    STACK_DZ_RANGE_M,
    THICK_TOLERANCE_M,
    house_stacked_sustained,
)
from simulator.tasks.template.single_arm_franka_cfg import (
    SingleArmFrankaObservationsCfg,
    SingleArmFrankaTaskEnvCfg,
    SingleArmFrankaTaskSceneCfg,
    SingleArmFrankaTerminationsCfg,
)
from simulator.utils.domain_randomization import (
    choose_object_reference_forms,
    randomize_light_conditions,
    randomize_objects_apart,
)

LIVING_OBJECTS_ROOT = ASSETS_ROOT / "scenes" / "living_room" / "objects"
TABLE_USD = str(ASSETS_ROOT / "scenes" / "table_0000" / "table_0000.usd")
TABLE_WORLD_POS: tuple[float, float, float] = (3.3, 1.1, 0.183)

# Nominal centers (env-local metres) chosen inside the Franka workspace and dual-camera FOV.
GREEN_NOMINAL_POS: tuple[float, float, float] = (3.295, 0.86, 0.405)
RED_NOMINAL_POS: tuple[float, float, float] = (3.425, 0.86, 0.375)


@configclass
class HouseAssemblySceneCfg(SingleArmFrankaTaskSceneCfg):
    """Scene configuration for the House Assembly precision stacking task."""

    scene: AssetBaseCfg = LIVING_ROOM_CFG.replace(prim_path="{ENV_REGEX_NS}/Scene")
    rect_light: AssetBaseCfg = AssetBaseCfg(prim_path="{ENV_REGEX_NS}/Scene/RectLight")

    table: AssetBaseCfg = AssetBaseCfg(
        prim_path="{ENV_REGEX_NS}/Scene/table",
        init_state=AssetBaseCfg.InitialStateCfg(pos=TABLE_WORLD_POS),
        spawn=sim_utils.UsdFileCfg(usd_path=TABLE_USD),
    )

    # Flat-top-up orientation using the verified 8-hull BridgeCompound collider.
    green_block: RigidObjectCfg = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Scene/green_block",
        spawn=sim_utils.UsdFileCfg(
            usd_path=str(LIVING_OBJECTS_ROOT / "Bridge" / "BridgeCompound.usda"),
            mass_props=MassPropertiesCfg(mass=0.1),
        ),
        init_state=RigidObjectCfg.InitialStateCfg(
            pos=GREEN_NOMINAL_POS,
            rot=GREEN_FLAT_TOP_ROT_WXYZ,
        ),
    )

    # Flat-base-down, ridge-up triangular roof prism.
    red_block: RigidObjectCfg = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Scene/red_block",
        spawn=sim_utils.UsdFileCfg(
            usd_path=str(LIVING_OBJECTS_ROOT / "Triangle" / "Triangle.usd"),
            mass_props=MassPropertiesCfg(mass=0.1),
        ),
        init_state=RigidObjectCfg.InitialStateCfg(
            pos=RED_NOMINAL_POS,
            rot=RED_FLAT_BASE_ROT_WXYZ,
        ),
    )


@configclass
class HouseAssemblyTerminationsCfg(SingleArmFrankaTerminationsCfg):
    """Termination configuration: timeout plus five-condition sustained stacking check."""

    success = DoneTerm(
        func=house_stacked_sustained,
        params={
            "green_block_cfg": SceneEntityCfg("green_block"),
            "red_block_cfg": SceneEntityCfg("red_block"),
            "span_tolerance": SPAN_TOLERANCE_M,
            "thick_tolerance": THICK_TOLERANCE_M,
            "dz_range": STACK_DZ_RANGE_M,
            "max_tilt_deg": MAX_TILT_DEG,
            "max_yaw_align_deg": MAX_YAW_ALIGN_DEG,
            "min_finger_open_sum": MIN_FINGER_OPEN_SUM_M,
            "min_ee_clearance": MIN_EE_CLEARANCE_ABOVE_ROOF_M,
            "max_lin_speed": MAX_SETTLE_LIN_SPEED_M_S,
            "settle_steps": DEFAULT_SETTLE_STEPS,
        },
    )


@configclass
class HouseAssemblyEnvCfg(SingleArmFrankaTaskEnvCfg):
    """Configuration for the House Assembly task environment (20 s episode limit)."""

    scene: HouseAssemblySceneCfg = HouseAssemblySceneCfg(env_spacing=15.0)
    observations: SingleArmFrankaObservationsCfg = SingleArmFrankaObservationsCfg()
    terminations: HouseAssemblyTerminationsCfg = HouseAssemblyTerminationsCfg()

    task_description: str = "pick up the triangle and stack it on top of the bridge."
    tracked_object_names: list[str] = ["green_block", "red_block"]
    fixed_object_names: list[str] = []
    recorded_light_names: list[str] = ["rect_light"]
    object_references: dict[str, dict[str, str]] = {
        "green_block": {"name": "bridge", "color": "green object"},
        "red_block": {"name": "triangle", "color": "red object"},
    }
    reference_weights: dict[str, float] = {"name": 0.99, "color": 0.01}
    task_description_template: str = "pick up the {red_block} and stack it on top of the {green_block}."

    # Default (Iteration-1) sampling offsets relative to nominal centers (m):
    # Green X 3.23–3.36, red X 3.36–3.49. Offsets may exceed the +0.24 m
    # verification boundary by up to 0.02 m. Check measured starts after recording.
    green_xy_range: tuple[tuple[float, float], tuple[float, float]] = ((-0.065, 0.065), (-0.078, 0.078))
    red_xy_range: tuple[tuple[float, float], tuple[float, float]] = ((-0.065, 0.065), (-0.078, 0.078))
    min_object_distance: float = 0.090

    def __post_init__(self) -> None:
        super().__post_init__()
        self.episode_length_s = 20

        self.viewer.eye = (0.8, 0.87, 0.67)
        self.viewer.lookat = (0.4, -1.3, -0.2)
        self.dynamic_reset_gripper_effort_limit = False
        # Prevent preceding scenes from contributing DLSS history to the
        # first policy observation. Keep the existing 30 Hz camera rate.
        self.sim.render.antialiasing_mode = "FXAA"
        self.sim.render_interval = 1

        # Preserve Entry's base and cameras. The Advanced home clears the rear
        # wall at the closest contact-free whole-degree J2 in the local scan.
        self.scene.robot.init_state.pos = (3.3, 0.35, 0.28)
        self.scene.robot.init_state.rot = (0.707, 0.0, 0.0, 0.707)

        self.scene.front.offset.pos = (3.3, 2.55, 1.1)
        self.scene.front.offset.rot = (0.0, 0.0, -0.58292, -0.81253)
        self.scene.front.offset.convention = "opengl"
        self.scene.front.spawn.focal_length = 55

        self.scene.robot.init_state.joint_pos = {
            "panda_joint1": 0.0,
            "panda_joint2": HOME_J2_RAD,
            "panda_joint3": 0.0,
            "panda_joint4": -3.0 * math.pi / 4.0,
            "panda_joint5": 0.0,
            "panda_joint6": math.pi / 2.0,
            "panda_joint7": math.pi / 4.0,
            "panda_finger_joint1": 0.04,
            "panda_finger_joint2": 0.04,
        }

        parse_usd_and_create_subassets(LIVING_ROOM_USD_PATH, self)

        domain_randomization(
            self,
            random_options=[
                randomize_objects_apart(
                    pose_ranges={
                        "green_block": {
                            "x": self.green_xy_range[0],
                            "y": self.green_xy_range[1],
                            "z": (0.0, 0.0),
                        },
                        "red_block": {
                            "x": self.red_xy_range[0],
                            "y": self.red_xy_range[1],
                            "z": (0.0, 0.0),
                        },
                    },
                    min_distance=self.min_object_distance,
                ),
                randomize_light_conditions(
                    "rect_light",
                    intensity_range=(4500.0, 5500.0),
                    color_variation=0.0,
                    textures=[],
                    color_temperature_range=(5300.0, 5900.0),
                ),
                choose_object_reference_forms(self.reference_weights),
            ],
        )


@configclass
class HouseAssemblyLeftRefillSceneCfg(HouseAssemblySceneCfg):
    """Mirrored nominal centers so red_block spawns to the left of green_block (dx < 0)."""

    green_block: RigidObjectCfg = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Scene/green_block",
        spawn=sim_utils.UsdFileCfg(
            usd_path=str(LIVING_OBJECTS_ROOT / "Bridge" / "BridgeCompound.usda"),
            mass_props=MassPropertiesCfg(mass=0.1),
        ),
        init_state=RigidObjectCfg.InitialStateCfg(
            pos=(RED_NOMINAL_POS[0], *GREEN_NOMINAL_POS[1:]),
            rot=GREEN_FLAT_TOP_ROT_WXYZ,
        ),
    )
    red_block: RigidObjectCfg = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Scene/red_block",
        spawn=sim_utils.UsdFileCfg(
            usd_path=str(LIVING_OBJECTS_ROOT / "Triangle" / "Triangle.usd"),
            mass_props=MassPropertiesCfg(mass=0.1),
        ),
        init_state=RigidObjectCfg.InitialStateCfg(
            pos=(GREEN_NOMINAL_POS[0], *RED_NOMINAL_POS[1:]),
            rot=RED_FLAT_BASE_ROT_WXYZ,
        ),
    )


@configclass
class HouseAssemblyLeftRefillEnvCfg(HouseAssemblyEnvCfg):
    """Left-side refill sampling. Nominal dx ranges from -0.26 to 0 m."""

    scene: HouseAssemblyLeftRefillSceneCfg = HouseAssemblyLeftRefillSceneCfg(env_spacing=15.0)
    green_xy_range: tuple[tuple[float, float], tuple[float, float]] = ((-0.065, 0.065), (-0.078, 0.078))
    red_xy_range: tuple[tuple[float, float], tuple[float, float]] = ((-0.065, 0.065), (-0.078, 0.078))
    min_object_distance: float = 0.090
