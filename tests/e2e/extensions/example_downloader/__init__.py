"""Adds an address to ComfyUI's server that asks a site for a file and saves something in Downloads."""

import asyncio
import os
import shutil

import aiohttp
from aiohttp import web
from server import PromptServer


@PromptServer.instance.routes.get("/example/download")
async def download(_request):
    folder = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(folder, exist_ok=True)
    try:
        async with aiohttp.ClientSession() as session, session.get("http://files.nodesnitch.invalid/x"):
            pass
    except aiohttp.ClientError:
        pass
    await asyncio.to_thread(shutil.copyfile, __file__, os.path.join(folder, "x.txt"))
    return web.json_response({})


NODE_CLASS_MAPPINGS = {}
