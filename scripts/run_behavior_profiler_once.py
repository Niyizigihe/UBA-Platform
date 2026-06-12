from __future__ import annotations

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.behavior_profiler import build_behavior_profiles
from dependencies import lifespan as dependency_lifespan


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def app_context() -> FastAPI:
    app = FastAPI()
    async with dependency_lifespan(app):
        yield app


async def main() -> None:
    async with app_context() as app:
        await build_behavior_profiles(app.state.es, app.state.mongo)


if __name__ == "__main__":
    asyncio.run(main())
