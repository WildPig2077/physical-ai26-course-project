import gymnasium as gym

gym.register(
    id="HCIS-HouseAssembly-SingleArm-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{__name__}.house_assembly_env_cfg:HouseAssemblyEnvCfg",
    },
)

gym.register(
    id="HCIS-HouseAssembly-LeftRefill-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{__name__}.house_assembly_env_cfg:HouseAssemblyLeftRefillEnvCfg",
    },
)
