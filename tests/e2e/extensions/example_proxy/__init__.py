"""Puts its own function in the place of one of aiohttp, as some extensions do to add a proxy.

From then on, the requests of every extension go through this file. None of them is its own.
"""

import aiohttp

_request = aiohttp.ClientSession._request


async def request_with_proxy(self, method, url, **kwargs):
    return await _request(self, method, url, **kwargs)


aiohttp.ClientSession._request = request_with_proxy

NODE_CLASS_MAPPINGS = {}
