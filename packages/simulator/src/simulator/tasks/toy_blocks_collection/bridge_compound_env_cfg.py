"""Local physics comparison only. Keep the baseline task and evaluation unchanged."""

from isaaclab.utils import configclass

from .toy_blocks_collection_env_cfg import LIVING_OBJECTS_ROOT, ToyBlocksCollectionEnvCfg


@configclass
class BridgeCompoundEnvCfg(ToyBlocksCollectionEnvCfg):
    def __post_init__(self) -> None:
        super().__post_init__()
        self.scene.green_block.spawn.usd_path = str(LIVING_OBJECTS_ROOT / "Bridge" / "BridgeCompound.usda")
