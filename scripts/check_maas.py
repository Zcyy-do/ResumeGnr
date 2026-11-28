from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.maas import get_llm, llm_mode, maas_configured


async def main() -> int:
    print(f"mode: {llm_mode()} | configured: {maas_configured()}")
    if not maas_configured():
        print("未配置 MAAS_BASE_URL / MAAS_API_KEY。请写入 /workspace/.env：")
        print("  MAAS_BASE_URL=https://your-endpoint/v1")
        print("  MAAS_API_KEY=sk-xxxx")
        print("  MAAS_MODEL=deepseek-v3")
        return 1
    ok, detail = await get_llm().probe()
    print(f"probe ok: {ok}")
    print(f"detail: {detail}")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))