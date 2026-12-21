"""Bounded Windows Isaac Lab startup check; does not record demonstrations."""
import argparse
import os
import threading

from isaaclab.app import AppLauncher


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', default=None, help='Optionally build and reset one course task.')
    parser.add_argument('--timeout', type=int, default=240)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()

    def expired():
        print('FAIL: startup check timed out.', flush=True)
        os._exit(124)

    watchdog = threading.Timer(args.timeout, expired)
    watchdog.daemon = True
    watchdog.start()
    app = None
    env = None
    try:
        app = AppLauncher(args).app
        from isaaclab.envs import ManagerBasedRLEnv  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        import simulator.tasks  # noqa: F401
        print('PASS: Isaac Lab, task registry and simulator imports.', flush=True)
        if args.task:
            import gymnasium as gym
            cfg = parse_env_cfg(args.task, device=args.device, num_envs=1)
            env = gym.make(args.task, cfg=cfg)
            env.reset()
            for _ in range(3):
                env.unwrapped.sim.render()
            print('PASS: task constructed, reset and rendered (no demonstration recorded).', flush=True)
        else:
            for _ in range(3):
                app.update()
    finally:
        if env is not None:
            env.close()
        if app is not None:
            app.close()
        watchdog.cancel()


if __name__ == '__main__':
    main()
