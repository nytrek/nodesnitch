<p align="center"><img src="docs/icon.svg" width="84" alt=""></p>
<h1 align="center">NodeSnitch</h1>
<p align="center">See what your ComfyUI custom nodes do on your computer.</p>

<p align="center"><img src="docs/demo.gif" width="800" alt="A workflow runs in ComfyUI. Halfway through, a message says that the extension example_style_tool opened the browser passwords. The NodeSnitch tab shows the exact file, the line of code and the time."></p>

ComfyUI's security policy says it clearly: "Custom nodes are arbitrary Python code and are trusted as much as any other
software the user chooses to install"
([source](https://github.com/Comfy-Org/ComfyUI/blob/master/SECURITY.md)). Any of them can read your files, run programs
and talk to any site, and ComfyUI does not tell you when they do.

NodeSnitch does. It adds a tab to the sidebar that says, for each extension and in plain words:

- which sites it contacts and which programs it runs,
- which files it reads, saves or deletes outside ComfyUI,
- whether it opens your passwords, keys or browser cookies,
- whether it runs pip to install packages, or changes ComfyUI or another extension,
- whether it loads a model file that runs code.

It also remembers. When an update makes an extension do something it had never done, you see it marked as **New**.

To see what it finds, read [what 44 popular extensions do on your computer](docs/what-44-extensions-do.md).

## Install

```
cd ComfyUI/custom_nodes
git clone https://github.com/nytrek/nodesnitch
```

Restart ComfyUI and open the whistle in the sidebar. There is nothing to configure and nothing else to install.
It works with Python 3.10 or later, and has been tested with ComfyUI 0.50 on Linux, macOS and Windows, including the
portable version.

## What it points out

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/panel-light.png">
    <img src="docs/panel-dark.png" width="560" alt="The NodeSnitch tab in ComfyUI. Under 'Worth a look' it says that an extension opened the browser passwords, with the exact file, the line of code and the time.">
  </picture>
</p>

| | |
|---|---|
| **Serious** | Opens passwords, keys, cookies or wallets, or looks for them. Changes what runs when your computer starts. Runs a command that downloads code and runs it, hides what it does or installs itself. Loads a model file that runs code. |
| **Worth a look** | Runs pip to install packages or uses `eval` or `exec`, which [ComfyUI's registry does not allow](https://docs.comfy.org/registry/standards). Removes packages. Changes files of ComfyUI or of another extension. Deletes files outside ComfyUI. Opens a port to your network. Contacts an address without a name. Loads compiled code. Does something new. |
| **Ordinary** | Everything else: sites, programs and files outside ComfyUI. |

These are facts, not accusations. Most extensions have a good reason for what they do, and you are the one who knows
whether you asked for it.

Expect a quiet list. In [a test](docs/what-44-extensions-do.md) that ran more than 2,000 nodes of 44 popular extensions,
17 of the extensions did nothing outside ComfyUI, 3 ran pip by themselves, and none did anything serious.

## What it cannot see

NodeSnitch is not an antivirus or a sandbox. It blocks nothing, and these are its limits:

- **An extension written to hide from it can do it.** They share the same Python process, so it could use compiled code
  that Python does not know about, or change NodeSnitch's list.
- **It does not see everything that compiled libraries do.** OpenCV or PyTorch can save a file and Python does not
  announce it. When the Hugging Face library downloads a model, you see huggingface.co, but not the servers that send
  the file.
- **It sees that a program starts, not what the program does later.**
- **It does not see the part of an extension that runs in your browser.**
- **Some extensions may start before it does.** ComfyUI runs the startup scripts in the order of the folders. The tab
  names the ones that ran earlier.
- **Sometimes it cannot tell who did something.** Then it says so instead of guessing.

If you need to be safe from an extension you do not trust, do not install it, or run ComfyUI in a virtual machine.

## Privacy

NodeSnitch makes no connections and has no telemetry or dependencies.

- The list stays in `ComfyUI/user/__nodesnitch/ledger.json`. Delete it to start again.
- The passwords and tokens that it recognizes in a command are replaced with dots before they are written.
- **Copy report** gives you a text to share, without the exact files or commands. It does include the names of folders
  and sites, so read it first.
- The tab only opens on the computer that runs ComfyUI. If yours is in Docker or on another machine, start it with the
  environment variable `NODESNITCH_ALLOW_REMOTE=1`. Everyone who can open your ComfyUI will be able to read the list.

## How it works

Python announces what it is about to do through [audit events](https://peps.python.org/pep-0578/): open a file, start a
program, connect to a site. NodeSnitch listens to them and reads the call stack to find out which extension is behind.

That last part is most of the work. An extension acts through libraries, threads and tasks that everybody shares, and
some replace a function of a library, so that the calls of all the others go through them. NodeSnitch follows each one
to whoever asked for it, says which library did it, and there is [a test for every case](tests/test_who.py).

To know who started a task or a thread, it wraps three functions of Python: `BaseEventLoop.create_task`,
`ThreadPoolExecutor.submit` and, before Python 3.12, `threading._start_new_thread`. They still do the same, and NodeSnitch
remembers who called them. It does not replace anything else in Python, in ComfyUI or in other extensions.

Trying is not doing, so it checks that the file or the program is there before it says that somebody used it. It cannot
check that with sites: "Contacted" means that the extension tried to connect.

Watching an action takes less than a tenth of a millisecond, and ComfyUI starts in the same time with and without it.

## If your extension is in the list

Being in the list is not a complaint, and when a library did it for you, the list says which one. But if NodeSnitch
blames your extension for something it did not do, that is a bug, and one of the worst it can have: please
[open an issue](https://github.com/nytrek/nodesnitch/issues).

## Similar tools

- [NetSan](https://github.com/retrodiffuse/ComfyUI-NetSan) watches the connections of each extension, and can block them.
- [custom-nodes-security-scan](https://github.com/christian-byrne/custom-nodes-security-scan) and
  [nodesafe](https://github.com/neuregex/nodesafe) read the code of an extension without running it. They can warn you
  before you install it. NodeSnitch tells you what really happened after.

## Development

```
uv run pytest
uv run ruff check . && uv run ty check nodesnitch
```

`tests/e2e/run.py` starts a real ComfyUI with six harmless extensions, the ones in the picture, and checks what
NodeSnitch says about them. `tests/e2e/panel.py` does the same in a browser. Use the Python that has ComfyUI's
requirements:

```
python tests/e2e/run.py PATH_TO_COMFYUI
```

## License

[MIT](LICENSE)
