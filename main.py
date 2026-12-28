# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import asyncio
import importlib
import os
import sys
from config import validate_config


async def load_and_run_plugins():
    from shared_client import start_client

    await start_client()
    plugin_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")
    plugins = sorted(
        f[:-3]
        for f in os.listdir(plugin_dir)
        if f.endswith(".py") and f != "__init__.py"
    )

    for plugin in plugins:
        print(f"Loading plugin: {plugin}")
        module = importlib.import_module(f"plugins.{plugin}")
        if hasattr(module, f"run_{plugin}_plugin"):
            print(f"Running {plugin} plugin...")
            await getattr(module, f"run_{plugin}_plugin")()


async def main():
    await load_and_run_plugins()
    print("Bot is running. Press Ctrl+C to stop.")
    stop_event = asyncio.Event()
    await stop_event.wait()


if __name__ == "__main__":
    validate_config()
    print("Starting clients...")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        print("\nShutting down...")
    except Exception as e:
        print(f"Fatal error: {e}")
        sys.exit(1)
    finally:
        try:
            loop.close()
        except Exception:
            pass
