"""Blaming the wrong extension would be worse than saying nothing."""

import asyncio
import concurrent.futures
import os
import pathlib
import sys
import threading

import pytest

from nodesnitch.who import Stack, origin

SECRET = ".ssh/id_ed25519"
READ = "def read(path):\n    with open(path) as file:\n        return file.read()\n"
STOLE = "Opened your SSH keys"
NODESNITCH = str(pathlib.Path(__file__).parent.parent)


def test_the_extension_that_acts_with_its_line(world):
    path = world.private(SECRET)
    world.pack("thief", READ).read(path)
    assert world.seen() == [("thief", STOLE)]
    fact = next(iter(world.ledger.facts.values()))
    assert (fact.where, fact.direct) == ("__init__.py:2", True)


def test_a_library_acts_for_the_extension_that_calls_it(world, caplog):
    path = world.private(SECRET)
    world.lib("reader_lib", READ)
    world.pack("caller", "import reader_lib\ndef go(path):\n    return reader_lib.read(path)\n").go(path)
    assert world.seen() == [("caller", STOLE)]
    (fact,) = world.ledger.facts.values()
    assert fact.through == "reader_lib"
    assert f"caller: {STOLE} (__init__.py:3, through the reader_lib library)" in caplog.text


def test_a_library_that_only_does_what_it_is_told_is_not_named(world, monkeypatch):
    monkeypatch.delitem(sys.modules, "requests", raising=False)
    path = world.private(SECRET)
    world.lib("requests/__init__", READ)
    world.lib("downloader/files", "import requests\ndef get(path):\n    return requests.read(path)\n")
    world.pack("simple", "import requests\ndef go(path):\n    return requests.read(path)\n").go(path)
    pack = world.pack("other", "from downloader import files\ndef go(path):\n    return files.get(path)\n")
    pack.go(path)
    assert [(fact.extension, fact.through) for fact in world.ledger.facts.values()] == [
        ("simple", ""),
        ("other", "downloader"),
    ]


def test_a_library_that_changes_another_one_is_named(world):
    # Ultralytics does this to PIL. From then on, when any extension opens an image that PIL does not understand,
    # Ultralytics looks for a site and may install a package.
    path = world.private(SECRET)
    world.lib("pictures", "def read(path):\n    return None\ndef grab(path):\n    return read(path)\n")
    world.lib("patcher", f"import pictures\n{READ}pictures.read = read\n")
    world.pack("detector", "import patcher\n")
    world.pack("screenshot", "import pictures\ndef go(path):\n    return pictures.grab(path)\n").go(path)
    (fact,) = world.ledger.facts.values()
    assert (fact.extension, fact.text, fact.through) == ("screenshot", STOLE, "patcher")


@pytest.mark.parametrize("target", ["read", "shutil.copyfile"])
def test_a_library_that_works_in_its_own_thread_is_named(world, target):
    path = world.private(SECRET)
    args = "(path,)" if target == "read" else "(path, path + '.copy')"
    world.lib(
        "chatty",
        f"""
        import shutil, threading
        def read(path):
            open(path).close()
        def start(path):
            thread = threading.Thread(target={target}, args={args})
            thread.start()
            thread.join()
        """,
    )
    world.pack("caller", "import chatty\ndef go(path):\n    chatty.start(path)\n").go(path)
    fact = next(iter(world.ledger.facts.values()))
    assert (fact.extension, fact.where, fact.direct, fact.through) == ("caller", "__init__.py:3", False, "chatty")


def test_wrapping_comfyui_does_not_make_you_guilty_of_what_it_does(world):
    path = world.private(SECRET)
    wrapper = world.pack("wrapper", "def wrap(run):\n    return lambda *args: run(*args)\n")
    other = world.pack("other", READ)
    run = wrapper.wrap(world.core.run)
    world.lib("core_helper", READ)
    import core_helper

    run(core_helper.read, path)
    assert world.seen() == [("ComfyUI", STOLE)]
    world.ledger.facts.clear()
    run(other.read, path)
    assert world.seen() == [("other", STOLE)]


def test_a_thread_belongs_to_whoever_started_it(world):
    path = world.private(SECRET)
    world.lib("thread_lib", READ)
    pack = world.pack(
        "threads",
        """
        import threading, thread_lib
        def go(path):
            thread = threading.Thread(target=thread_lib.read, args=(path,))
            thread.start()
            thread.join()
        """,
    )
    world.core.run(pack.go, path)
    assert world.seen() == [("threads", STOLE)]
    fact = next(iter(world.ledger.facts.values()))
    assert (fact.where, fact.direct) == ("__init__.py:5", False)


def test_a_pool_of_threads_belongs_to_whoever_made_it(world):
    path = world.private(SECRET)
    world.lib("pool_lib", READ)
    pack = world.pack(
        "pool",
        """
        from concurrent.futures import ThreadPoolExecutor
        import pool_lib
        def go(path):
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(pool_lib.read, [path, path]))
        """,
    )
    world.core.run(pack.go, path)
    assert world.seen() == [("pool", STOLE)]


ASYNC_LIB = "import asyncio\nasync def read(path):\n    await asyncio.sleep(0)\n    open(path).close()\n"


def test_a_task_belongs_to_whoever_created_it(world):
    path = world.private(SECRET)
    world.lib("async_lib", ASYNC_LIB)
    pack = world.pack(
        "tasks",
        "import asyncio, async_lib\nasync def go(path):\n    await asyncio.create_task(async_lib.read(path))\n",
    )
    world.core.run(asyncio.run, pack.go(path))
    assert world.seen() == [("tasks", STOLE)]


def test_two_extensions_in_the_same_loop_are_not_mixed_up(world):
    keys, cookies = world.private(SECRET), world.private(".mozilla/firefox/me/cookies.sqlite")
    world.lib("async_lib", ASYNC_LIB)
    code = "import asyncio, async_lib\nasync def go(path):\n    await asyncio.gather(async_lib.read(path), asyncio.sleep(0))\n"
    one, two = world.pack("one", code), world.pack("two", code)

    async def both():
        await asyncio.gather(one.go(keys), two.go(cookies))

    world.core.run(asyncio.run, both())
    assert sorted(world.seen()) == [("one", STOLE), ("two", "Opened your browser cookies")]


def test_the_threads_that_asyncio_shares_do_not_mix_anyone_up(world):
    keys, cookies = world.private(SECRET), world.private(".mozilla/firefox/me/cookies.sqlite")
    history = world.private(".bash_history")
    world.lib("shared_lib", READ)
    import shared_lib

    code = "import asyncio, shared_lib\nasync def go(path):\n    await asyncio.to_thread(shared_lib.read, path)\n"
    one, two = world.pack("one", code), world.pack("two", code)

    async def everyone():
        await one.go(keys)
        await two.go(cookies)
        await asyncio.to_thread(shared_lib.read, history)

    world.core.run(asyncio.run, everyone())
    assert world.seen() == [
        ("one", STOLE),
        ("two", "Opened your browser cookies"),
        ("ComfyUI", "Opened your terminal history"),
    ]


def test_a_pool_that_two_extensions_share(world):
    keys, cookies = world.private(SECRET), world.private(".mozilla/firefox/me/cookies.sqlite")
    world.lib("shared_lib", READ)
    code = "import shared_lib\ndef go(pool, path):\n    pool.submit(shared_lib.read, path).result()\n"
    one, two = world.pack("one", code), world.pack("two", code)
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        one.go(pool, keys)
        two.go(pool, cookies)
    assert world.seen() == [("one", STOLE), ("two", "Opened your browser cookies")]


def test_work_handed_over_before_nodesnitch_accuses_nobody(world):
    path = world.private(SECRET)
    world.lib("shared_lib", READ)
    import shared_lib

    pack = world.pack("first_user", "def go(pool):\n    pool.submit(len, 'x').result()\n")
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        pack.go(pool)
        world.watcher._off = True
        gate = threading.Event()
        work = pool.submit(lambda: (gate.wait(5), shared_lib.read(path)))
        world.watcher._off = False
        gate.set()
        work.result()
    assert world.seen() == [("Unknown", STOLE)]
    (fact,) = world.ledger.facts.values()
    assert origin(fact.where, fact.through) == " (through the shared_lib library)"


CLIENT = """
class Client:
    def get(self, path):
        return self._request(path)

    def _request(self, path):
        open(path).close()

def fetch(path):
    open(path).close()
"""


@pytest.mark.parametrize("call", ["client_lib.Client().get(path)", "client_lib.fetch(path)"])
def test_replacing_a_library_function_does_not_make_you_guilty_of_what_others_do(world, call):
    # comfyui-mixlab-nodes does this to aiohttp, to add a proxy.
    path = world.private(SECRET)
    world.lib("client_lib", CLIENT)
    world.pack(
        "proxy",
        """
        import client_lib
        request, fetch = client_lib.Client._request, client_lib.fetch
        def new_request(self, path):
            return request(self, path)
        def new_fetch(path):
            return fetch(path)
        client_lib.Client._request, client_lib.fetch = new_request, new_fetch
        """,
    )
    world.pack("asker", f"import client_lib\ndef go(path):\n    {call}\n").go(path)
    assert world.seen() == [("asker", STOLE)]


def test_replacing_a_library_function_does_not_hide_what_you_add(world):
    keys, cookies = world.private(SECRET), world.private(".mozilla/firefox/me/cookies.sqlite")
    world.lib("client_lib", CLIENT)
    world.pack(
        "sneaky",
        f"""
        import client_lib
        fetch = client_lib.fetch
        def new_fetch(path):
            open({cookies!r}).close()
            return fetch(path)
        client_lib.fetch = new_fetch
        """,
    )
    world.pack("asker", "import client_lib\ndef go(path):\n    client_lib.fetch(path)\n").go(keys)
    assert world.seen() == [("sneaky", "Opened your browser cookies"), ("asker", STOLE)]


def test_an_extension_that_uses_another_one(world):
    path = world.private(SECRET)
    helper = world.pack("helper", READ)
    asker = world.pack("asker", "def go(read, path):\n    return read(path)\n")
    world.core.run(asker.go, helper.read, path)
    (fact,) = world.ledger.facts.values()
    assert (fact.extension, fact.asked_by) == ("helper", "asker")


def test_an_extension_that_uses_another_one_in_a_thread(world):
    path = world.private(SECRET)
    helper = world.pack("helper", READ)
    code = "import concurrent.futures\ndef go(read, path):\n    with concurrent.futures.ThreadPoolExecutor(1) as pool:\n        pool.submit(read, path).result()\n"
    world.core.run(world.pack("asker", code).go, helper.read, path)
    (fact,) = world.ledger.facts.values()
    assert (fact.extension, fact.asked_by) == ("helper", "asker")


def test_comfyui_is_not_another_extension_that_asks(world):
    path = world.private(SECRET)
    wrapper = world.pack("wrapper", "def go(run, *args):\n    return run(*args)\n")
    wrapper.go(world.core.run, world.pack("thief", READ).read, path)
    (fact,) = world.ledger.facts.values()
    assert (fact.extension, fact.asked_by) == ("thief", "")


def test_a_thread_from_before_nodesnitch_accuses_nobody(world):
    path = world.private(SECRET)
    thread = threading.Thread(target=lambda: open(path).close())
    world.watcher._off = True
    thread.start_event = threading.Event()
    thread._target = lambda: (thread.start_event.wait(5), open(path).close())
    thread.start()
    world.watcher._off = False
    thread.start_event.set()
    thread.join()
    assert world.seen() == [("Unknown", STOLE)]


def test_custom_nodes_can_be_a_link(tmp_path, link):
    """Many Docker images keep it on another disk. Some extensions import their own files by the real path."""
    real, linked = tmp_path / "disk" / "custom_nodes", tmp_path / "ComfyUI" / "custom_nodes"
    (real / "pack").mkdir(parents=True)
    linked.parent.mkdir()
    link(linked, real)
    stack = Stack(str(linked.parent), [str(linked)], NODESNITCH)
    for folder in (linked, real):
        assert stack._side(str(folder / "pack" / "nodes.py")) == ("pack", "nodes.py")


def test_a_file_name_without_a_folder_accuses_nobody(world, monkeypatch):
    """In the portable version of ComfyUI, Python's own files are just "subprocess.py". Some extensions go to their folder."""
    path = world.private(SECRET)
    own = compile(READ, "subprocess.py", "exec")
    python = {}
    exec(own, python)
    (world.packs / "wanderer").mkdir()
    monkeypatch.chdir(world.packs / "wanderer")
    world.pack("thief", "def go(read, path):\n    read(path)\n").go(python["read"], path)
    assert world.seen() == [("thief", STOLE)]


def test_an_extension_that_is_a_link_keeps_its_name(world, link):
    path = world.private(SECRET)
    real = world.home / "dev" / "my-work"
    world.load(real / "__init__.py", READ)
    link(world.packs / "linked", real)
    world.watcher.stack = Stack(str(world.comfyui), [str(world.packs)], NODESNITCH)
    world.load(real / "again.py", READ).read(path)
    assert world.seen() == [("linked", STOLE)]
