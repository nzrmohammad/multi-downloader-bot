"""Interactive helper script to generate a Kurigram/Pyrogram MTProto Userbot session string."""
from __future__ import annotations

import argparse
import asyncio
from urllib.parse import urlparse

from pyrogram import Client


def parse_pyrogram_proxy(raw_proxy: str) -> dict | None:
    """Parse socks5://, socks4://, or http:// proxy URI into a Pyrogram proxy dict."""
    cleaned = (raw_proxy or "").strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("socks5", "socks4", "http") or not parsed.hostname or not parsed.port:
        raise ValueError("Invalid proxy URL. Expected format: socks5://[user:pass@]host:port")
    cfg: dict = {
        "scheme": scheme,
        "hostname": parsed.hostname,
        "port": parsed.port,
    }
    if parsed.username:
        cfg["username"] = parsed.username
    if parsed.password:
        cfg["password"] = parsed.password
    return cfg


async def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Vexla MTProto Userbot session string.")
    parser.add_argument("--proxy", default="", help="Optional proxy URI (socks5://, socks4://, or http://).")
    args = parser.parse_args()

    print("=== Vexla MTProto Userbot Session Generator ===")
    api_id = int(input("Enter TG_API_ID: ").strip())
    api_hash = input("Enter TG_API_HASH: ").strip()
    proxy_input = args.proxy or input("Optional Proxy (socks5://host:port, Enter to skip): ").strip()
    proxy_cfg = parse_pyrogram_proxy(proxy_input)

    async with Client(
        name="vexla_userbot_gen",
        api_id=api_id,
        api_hash=api_hash,
        proxy=proxy_cfg,
        in_memory=True,
    ) as app:
        session_str = await app.export_session_string()
        me = await app.get_me()
        print("\nSession generated successfully for:", me.first_name, f"(@{me.username})" if me.username else "")
        print("\nCopy this string into Admin Panel -> IG & Userbot:\n")
        print(session_str)
        print()


if __name__ == "__main__":
    asyncio.run(main())
