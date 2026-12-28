# What 44 popular ComfyUI extensions do on your computer

A ComfyUI extension is a normal program. It can open your files, run other programs and use the internet, and ComfyUI
does not tell you when it does. I wanted to know what the popular ones really do, so I ran 45 of them in a closed box
and wrote down everything they did outside ComfyUI.

One needs a graphics card and did not load. This is what the other 44 did:

- **Nothing looked like an attack.**
- 17 did nothing outside ComfyUI.
- 21 contacted a site. 15 of them asked Hugging Face for a model.
- 11 ran other programs, or tried to. It was mostly ffmpeg, git and pip.
- 3 installed Python packages without asking.

The biggest surprises did not come from the extensions. They came from the libraries that the extensions use, where even
the author may not notice them.

## A node that finds objects also tells Google Analytics

[ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG) has nodes that find objects in a picture with YOLO. They need a
library called Ultralytics, and [the README](https://github.com/1038lab/ComfyUI-RMBG/blob/dfab7036c4e295ab37d67d39b76e2bf06205cea7/README.md?plain=1#L277) tells you to install it only if you want
those nodes. I ran one, and this is what I saw:

<p align="center"><img src="google-analytics.png" width="312" alt="What ComfyUI-RMBG did, in the NodeSnitch tab. It contacted huggingface.co, us.aws.cdn.hf.co and one.one.one.one, and saved files in ~/.config. The last line is open. It says: contacted www.google-analytics.com, started in ComfyUI-RMBG/py/AILab_Yolo.py, line 256, through the ultralytics library."></p>

[That line](https://github.com/1038lab/ComfyUI-RMBG/blob/dfab7036c4e295ab37d67d39b76e2bf06205cea7/py/AILab_Yolo.py#L256) only uses the model. It is Ultralytics that
[sends a message to Google Analytics](https://github.com/ultralytics/ultralytics/blob/v8.4.263/ultralytics/utils/events.py) afterwards, unless you turn it off. To
read it, I used a test model of mine and caught the message before it left the box. This is part of it:

```json
{
  "client_id": "831b71acef3c...",
  "events": [{
    "name": "predict",
    "params": {
      "CPU": "(the name of your processor)",
      "env": "Linux",
      "python": "3.13",
      "torch": "2.16.0+cpu",
      "model": "my-private-project.pt",
      "n": 1,
      "pixels": 307200,
      "inference_ms": 1232.279
    }
  }]
}
```

It says which processor you have, how many pictures you used, how big they are and the file name of the model.
`client_id` is made from your network card and the name of your computer, so it stays the same. Your pictures are not
sent, and neither is the folder of the model.

Ultralytics [explains this in its documentation](https://docs.ultralytics.com/help/privacy/) and says that the data is
anonymous. To turn it off, run this with the Python that ComfyUI uses:

```
python -c "from ultralytics import settings; settings.update(sync=False)"
```

## One library can change how every extension opens pictures

[ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) has a node that takes a picture of your screen. Alone, that
is all it did. Next to other extensions, [the same line](https://github.com/kijai/ComfyUI-KJNodes/blob/01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db/nodes/image_nodes.py#L700) also seemed to contact
`dns.google`.

It was Ultralytics again, loaded by another extension. When it loads, it
[replaces the function](https://github.com/ultralytics/ultralytics/blob/v8.4.263/ultralytics/utils/patches.py#L121) that Python programs normally use to open
pictures, for the whole of ComfyUI. From then on, when any extension opens a picture that cannot be read, Ultralytics
looks for internet and installs a package that can open iPhone photos. My box has no screen, so the picture was empty,
and that was enough.

To be sure, I tried it in another box with nothing else. Opening a broken picture only gave an error. After loading
Ultralytics, the same line downloaded and installed `pillow-heif`.

So an extension can end up installing a package because of a library that a different extension loaded. If you do not
want that, start ComfyUI with `YOLO_AUTOINSTALL=False` in the environment.

## Three extensions install packages by themselves

ComfyUI's registry [does not allow it](https://docs.comfy.org/registry/standards), and one of its reasons is to prevent
attacks through packages. These three do it:

- **ComfyUI_Custom_Nodes_AlekPet** [installs what its translation nodes need](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/__init__.py#L212) when ComfyUI
  starts: a package from PyPI, another from GitHub and a language model.
- **comfyui_LLM_party** [installs a package for Discord](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/install.py#L298) every time ComfyUI starts. It looks
  for `py-cord[voice]`, but Python calls that package `py-cord`, so it never finds it and asks for it again.
- **comfyui-photoshop** [removes two packages and installs one](https://github.com/NimaNzrii/comfyui-photoshop/blob/d26c8f67e423f6778843260b99c513fb8da924bf/py/nodeRemoteConnection.py#L27) when you use
  its node and a library does not load.

## A tool that lets the model run code

comfyui_LLM_party did 25 different things, more than any other. It is a toolbox to build assistants, so most of its
nodes are there to search the web, send messages or read files.

There is one to use with care. It [lets the language model write Python](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/interpreter.py#L78) and
[runs it](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/interpreter.py#L16) with the same permissions as ComfyUI. If your assistant also reads web
pages or documents, whoever wrote them can try to tell it what to run.

## How I did it

Each extension ran alone, in a real ComfyUI on Linux, in a box that could not see my files or my network. I opened the
pages that it adds and ran every node that can run by itself. Then I ran all of them together, to see if something
changed. After that I looked for each thing in the code. The links in the list go to the exact line.

## What this does not tell you

- It is a picture of one day, 27 December 2026. Any update can change it.
- A little more than 2,000 of their 3,500 nodes ran, with their default values. One in five of those stopped with an
  error. Most of the others need a model or another node first.
- There was no graphics card. I also cut the internet for the nodes that download big files, so "contacted" means that
  the extension tried to.
- Compiled code can do things that Python does not see, and an extension written to hide could hide from this.
- I chose well-known extensions by hand. It is not an exact top 44, but 38 of them have more than 1,000 stars.

## The whole list

The ones with the most stars go first.

| Extension | What it did outside ComfyUI |
|---|---|
| [ComfyUI-Manager](https://github.com/Comfy-Org/ComfyUI-Manager) | Got its lists of extensions from [GitHub](https://github.com/Comfy-Org/ComfyUI-Manager/blob/fdff9ddc94c296d5c64b59734e0889e14f34fe9c/glob/manager_util.py#L273) and [`api.comfy.org`](https://github.com/Comfy-Org/ComfyUI-Manager/blob/fdff9ddc94c296d5c64b59734e0889e14f34fe9c/glob/manager_util.py#L273), and its news from [another page of GitHub](https://github.com/Comfy-Org/ComfyUI-Manager/blob/fdff9ddc94c296d5c64b59734e0889e14f34fe9c/glob/manager_server.py#L2119). Ran [`git`](https://github.com/Comfy-Org/ComfyUI-Manager/blob/fdff9ddc94c296d5c64b59734e0889e14f34fe9c/prestartup_script.py#L555), [`pip`](https://github.com/Comfy-Org/ComfyUI-Manager/blob/fdff9ddc94c296d5c64b59734e0889e14f34fe9c/glob/manager_util.py#L119) and [`uv`](https://github.com/Comfy-Org/ComfyUI-Manager/blob/fdff9ddc94c296d5c64b59734e0889e14f34fe9c/glob/manager_util.py#L130) to see what is installed. |
| [ComfyUI-WanVideoWrapper](https://github.com/kijai/ComfyUI-WanVideoWrapper) | Asked [Hugging Face](https://github.com/kijai/ComfyUI-WanVideoWrapper/blob/a7439db30bed0c5b5fa437d77ae8a7bb220dfd00/unianimate/nodes.py#L736) for a model. |
| [ComfyUI-Copilot](https://github.com/AIDC-AI/ComfyUI-Copilot) | Asked [its own server](https://github.com/AIDC-AI/ComfyUI-Copilot/blob/a5aa6acd992fe3b42b9482d30899cdf314cdbe1c/backend/controller/llm_api.py#L63) which language models it has. Its README says that this service is now suspended. |
| [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux) | Asked [Hugging Face](https://github.com/Fannovel16/comfyui_controlnet_aux/blob/31f5a0558a8453ba1305d5fc10b4f75ed8f82b7c/src/custom_controlnet_aux/util.py#L337) and [PyTorch's site](https://github.com/Fannovel16/comfyui_controlnet_aux/blob/31f5a0558a8453ba1305d5fc10b4f75ed8f82b7c/src/custom_controlnet_aux/util.py#L301) for models. The albumentations library asked [`pypi.org`](https://github.com/Fannovel16/comfyui_controlnet_aux/blob/31f5a0558a8453ba1305d5fc10b4f75ed8f82b7c/src/custom_controlnet_aux/diffusion_edge/denoising_diffusion_pytorch/data.py#L19) if there is a new version of itself. |
| [rgthree-comfy](https://github.com/rgthree/rgthree-comfy) | Got its logo from [its own site](https://github.com/rgthree/rgthree-comfy/blob/274be266c91a00b99123230ba6b7cba210e48fd5/py/pyproject.py#L77). |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) | Asked [Hugging Face](https://github.com/kijai/ComfyUI-KJNodes/blob/01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db/nodes/nodes.py#L1621) for a model. Ran [`grim`](https://github.com/kijai/ComfyUI-KJNodes/blob/01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db/nodes/image_nodes.py#L700) to take a picture of the screen, which is what that node is for. Next to other extensions, Ultralytics contacted [`one.one.one.one`](https://github.com/kijai/ComfyUI-KJNodes/blob/01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db/nodes/image_nodes.py#L700) and [`dns.google`](https://github.com/kijai/ComfyUI-KJNodes/blob/01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db/nodes/image_nodes.py#L700), as explained above. |
| [ComfyUI-Impact-Pack](https://github.com/ltdrdata/ComfyUI-Impact-Pack) | Asked [Hugging Face](https://github.com/ltdrdata/ComfyUI-Impact-Pack/blob/d85521874f1f6491379840b87df31cb281b057e4/modules/impact/hf_nodes.py#L46) for a model. |
| [ComfyUI_LayerStyle](https://github.com/chflame163/ComfyUI_LayerStyle) | Asked [Hugging Face](https://github.com/chflame163/ComfyUI_LayerStyle/blob/ec0254330dccc709009b11e08ea4cbf77903bf41/py/vqa_prompt.py#L65) for a model. |
| [ComfyUI-Easy-Use](https://github.com/yolain/ComfyUI-Easy-Use) | Asked [Hugging Face](https://github.com/yolain/ComfyUI-Easy-Use/blob/f552f400d00bd4d5f9b87fde72ec5759a7626a10/py/libs/image.py#L188) for a model. When it did not answer, asked [a copy of it](https://github.com/yolain/ComfyUI-Easy-Use/blob/f552f400d00bd4d5f9b87fde72ec5759a7626a10/py/libs/utils.py#L232). Asked [Stability AI](https://github.com/yolain/ComfyUI-Easy-Use/blob/f552f400d00bd4d5f9b87fde72ec5759a7626a10/py/libs/api/stability.py#L133) about the user's account, for the nodes that use that service. |
| [ComfyUI-AdvancedLivePortrait](https://github.com/PowerHouseMan/ComfyUI-AdvancedLivePortrait) | The Ultralytics library saved its settings in [`~/.config`](https://github.com/PowerHouseMan/ComfyUI-AdvancedLivePortrait/blob/3bba732915e22f18af0d221b9c5c282990181f1b/nodes.py#L13). |
| [ComfyUI-HunyuanVideoWrapper](https://github.com/kijai/ComfyUI-HunyuanVideoWrapper) | Asked [Hugging Face](https://github.com/kijai/ComfyUI-HunyuanVideoWrapper/blob/fcbd6729a9b0b8ff6037c598bbada4a6bdc6d967/nodes.py#L720) for a model. |
| [comfyui_LLM_party](https://github.com/heshengtao/comfyui_LLM_party) | When it starts: installed [a package for Discord](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/install.py#L282) and looked for [a sound library](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/install.py#L249). Its libraries looked for [ffmpeg](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/movie_editor.py#L1) and read [the details of the processor](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/install.py#L141). Each of its nodes does one thing: run [code given as text](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/interpreter.py#L55); search in [Google](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/search_web.py#L41), [Bing](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/search_web.py#L220), [DuckDuckGo](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/search_web.py#L377) or [Wikipedia](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/wikipedia.py#L144); read [the BBC's news](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/RSS.py#L26) or [a web page](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/tools/load_file.py#L205); use [WeChat](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/WeChat_Official.py#L9), [Feishu](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/feishu_get_history_msg.py#L16) or [Gitee](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/file_online_delete.py#L39); upload a picture to [`sm.ms`](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/image_hosting.py#L42); get models and other files from [Hugging Face](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/stt.py#L30), [GitHub](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/easyocr_function.py#L230) or [OpenAI](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/openai_ebd.py#L295); talk to [GPT-SoVITS](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/gpt_sovits.py#L15) or [Redis](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/load_redis.py#L50) on the same computer; open [a browser](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/html2img.py#L12); save a model in [`~/.EasyOCR`](https://github.com/heshengtao/comfyui_LLM_party/blob/3790b26a438bb8e77c1ad24d93870f710cc8ae41/custom_tool/easyocr_function.py#L230). |
| [ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG) | Asked [Hugging Face](https://github.com/1038lab/ComfyUI-RMBG/blob/dfab7036c4e295ab37d67d39b76e2bf06205cea7/py/AILab_utils.py#L237) for models. The Ultralytics library contacted [Google Analytics](https://github.com/1038lab/ComfyUI-RMBG/blob/dfab7036c4e295ab37d67d39b76e2bf06205cea7/py/AILab_Yolo.py#L256), looked for internet with [`one.one.one.one`](https://github.com/1038lab/ComfyUI-RMBG/blob/dfab7036c4e295ab37d67d39b76e2bf06205cea7/py/AILab_Yolo.py#L256) and saved its settings in [`~/.config`](https://github.com/1038lab/ComfyUI-RMBG/blob/dfab7036c4e295ab37d67d39b76e2bf06205cea7/py/AILab_Yolo.py#L163). |
| [ComfyUI-LivePortraitKJ](https://github.com/kijai/ComfyUI-LivePortraitKJ) | Asked [Hugging Face](https://github.com/kijai/ComfyUI-LivePortraitKJ/blob/4d9dc6205b793ffd0fb319816136d9b8c0dbfdff/liveportrait/utils/landmark_runner.py#L96) for a model. |
| [ComfyUI-Crystools](https://github.com/crystian/ComfyUI-Crystools) | Read [the name of the processor](https://github.com/crystian/ComfyUI-Crystools/blob/2f18256c5b5063937106f29a8e0a7db3ae3869b7/general/hardware.py#L52). |
| [ComfyUI-VideoHelperSuite](https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite) | Ran the copies of [ffmpeg](https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite/blob/079c7abc852394afeec2f516696b13372e23fb35/videohelpersuite/utils.py#L27) that it found, to choose the best one. |
| [comfyui-mixlab-nodes](https://github.com/shadowcz007/comfyui-mixlab-nodes) | Asked [Hugging Face](https://github.com/shadowcz007/comfyui-mixlab-nodes/blob/e8c9ff55c78da92ed8dc06c3943d7a149f7111a3/nodes/tsr/models/tokenizers/image.py#L27) and [a copy of it](https://github.com/shadowcz007/comfyui-mixlab-nodes/blob/e8c9ff55c78da92ed8dc06c3943d7a149f7111a3/nodes/MiniCPMNode.py#L75) for models, [`fal.run`](https://github.com/shadowcz007/comfyui-mixlab-nodes/blob/e8c9ff55c78da92ed8dc06c3943d7a149f7111a3/nodes/FalVideo.py#L219) to make a video, and [`example.com`](https://github.com/shadowcz007/comfyui-mixlab-nodes/blob/e8c9ff55c78da92ed8dc06c3943d7a149f7111a3/nodes/FalVideo.py#L251), the example address in one of its nodes. Its video libraries looked for [ffmpeg](https://github.com/shadowcz007/comfyui-mixlab-nodes/blob/e8c9ff55c78da92ed8dc06c3943d7a149f7111a3/nodes/scenedetectNode.py#L11). |
| [comfyui-photoshop](https://github.com/NimaNzrii/comfyui-photoshop) | When its node could not load a library, ran pip to remove [two packages](https://github.com/NimaNzrii/comfyui-photoshop/blob/d26c8f67e423f6778843260b99c513fb8da924bf/py/nodeRemoteConnection.py#L31) and install [one](https://github.com/NimaNzrii/comfyui-photoshop/blob/d26c8f67e423f6778843260b99c513fb8da924bf/py/nodeRemoteConnection.py#L37). |
| [ComfyUI-Florence2](https://github.com/kijai/ComfyUI-Florence2) | Asked [Hugging Face](https://github.com/kijai/ComfyUI-Florence2/blob/9ece3de914214c5f581d725167bc9d0eeb0d1120/nodes.py#L249) for a model. |
| [ComfyUI-Lora-Manager](https://github.com/willmiao/ComfyUI-Lora-Manager) | Saved its settings in [`~/.config`](https://github.com/willmiao/ComfyUI-Lora-Manager/blob/dd65c6d0534517480b9bd2138a0290f89ac891a3/py/services/settings_manager.py#L2410). Asked [Civitai](https://github.com/willmiao/ComfyUI-Lora-Manager/blob/dd65c6d0534517480b9bd2138a0290f89ac891a3/py/services/downloader.py#L1280) about models and [`models.dev`](https://github.com/willmiao/ComfyUI-Lora-Manager/blob/dd65c6d0534517480b9bd2138a0290f89ac891a3/py/services/llm_service.py#L97) for a list of language models. Ran [`git`](https://github.com/willmiao/ComfyUI-Lora-Manager/blob/dd65c6d0534517480b9bd2138a0290f89ac891a3/py/routes/handlers/misc_handlers.py#L136) to know its own version. |
| [ComfyUI_UltimateSDUpscale](https://github.com/ssitu/ComfyUI_UltimateSDUpscale) | Downloaded part of its code from [GitHub](https://github.com/ssitu/ComfyUI_UltimateSDUpscale/blob/a5547db9e1d07d3318bb21e9e9c474f4c1e9c8df/__init__.py#L20), but only because I had copied it without that part. ComfyUI-Manager copies all of it. |
| [ComfyUI_Custom_Nodes_AlekPet](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet) | When it starts, looked at [what is installed](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/__init__.py#L170) and installed [googletrans-py](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/__init__.py#L142), [argos-translate](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/__init__.py#L142) and [a language model](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/ArgosTranslateNode/argos_translate_node.py#L5). The spaCy library got [a list of versions](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/ArgosTranslateNode/argos_translate_node.py#L5) from GitHub and saved the model in [`~/.local`](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/ArgosTranslateNode/argos_translate_node.py#L5). To translate, it used [Google](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/GoogleTranslateNode/google_translate_node.py#L64) and [Argos](https://github.com/AlekPet/ComfyUI_Custom_Nodes_AlekPet/blob/6a908cf0c9f7188945c0c4cf665e6b9d7294673a/ArgosTranslateNode/argos_translate_node.py#L130). |
| [comfyui-deploy](https://github.com/BennyKok/comfyui-deploy) | Ran [`git`](https://github.com/BennyKok/comfyui-deploy/blob/0f75c4d362e3841748db3f5d0d1db8859099dc92/prestartup_script.py#L69) to show its own version, and the copies of [ffmpeg](https://github.com/BennyKok/comfyui-deploy/blob/0f75c4d362e3841748db3f5d0d1db8859099dc92/comfy-nodes/external_video.py#L35) that it found, to choose the best one. |
| [ComfyUI_essentials](https://github.com/cubiq/ComfyUI_essentials) | Asked [Hugging Face](https://github.com/cubiq/ComfyUI_essentials/blob/9d9f4bedfc9f0321c19faf71855e228c93bd0dc9/segmentation.py#L19) for a model. The rembg library got another from [GitHub](https://github.com/cubiq/ComfyUI_essentials/blob/9d9f4bedfc9f0321c19faf71855e228c93bd0dc9/image.py#L789) and saved it in [`~/.rembg`](https://github.com/cubiq/ComfyUI_essentials/blob/9d9f4bedfc9f0321c19faf71855e228c93bd0dc9/image.py#L789). |
| [comfy_mtb](https://github.com/melMass/comfy_mtb) | Asked [Hugging Face](https://github.com/melMass/comfy_mtb/blob/b35b5d8a17c0d59e80a8b3627b679c2c1003d04f/nodes/vitmatte.py#L32) for a model. Asked [Unsplash](https://github.com/melMass/comfy_mtb/blob/b35b5d8a17c0d59e80a8b3627b679c2c1003d04f/nodes/generate.py#L100) for a random photo and [Wikimedia](https://github.com/melMass/comfy_mtb/blob/b35b5d8a17c0d59e80a8b3627b679c2c1003d04f/nodes/image_processing.py#L722) for the example picture of a node. Looked for [Postshot](https://github.com/melMass/comfy_mtb/blob/b35b5d8a17c0d59e80a8b3627b679c2c1003d04f/nodes/postshot.py#L231), a program that you install yourself. |
| [ComfyUI_VLM_nodes](https://github.com/gokayfem/ComfyUI_VLM_nodes) | Asked [Hugging Face](https://github.com/gokayfem/ComfyUI_VLM_nodes/blob/3f9612774e862f94d1dfbe3a1b36375a52870382/nodes/runtime.py#L145) for a model. |
| [Plush-for-ComfyUI](https://github.com/glibsonoran/Plush-for-ComfyUI) | Looked for [Ollama](https://github.com/glibsonoran/Plush-for-ComfyUI/blob/a9e824e6717039edea45bc157b88db3ff31bcc22/utils.py#L45) on the same computer. |

These 17 did nothing outside ComfyUI: [AIGODLIKE-ComfyUI-Translation](https://github.com/AIGODLIKE/AIGODLIKE-ComfyUI-Translation), [ComfyUI-Advanced-ControlNet](https://github.com/Kosinkadink/ComfyUI-Advanced-ControlNet), [ComfyUI-AnimateDiff-Evolved](https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved), [ComfyUI-AutomaticCFG](https://github.com/Extraltodeus/ComfyUI-AutomaticCFG), [ComfyUI-Custom-Scripts](https://github.com/pythongosssss/ComfyUI-Custom-Scripts), [ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF), [ComfyUI-Inspire-Pack](https://github.com/ltdrdata/ComfyUI-Inspire-Pack), [ComfyUI-LTXVideo](https://github.com/Lightricks/ComfyUI-LTXVideo), [comfyui-ollama](https://github.com/stavsap/comfyui-ollama), [ComfyUI-Prompt-Assistant](https://github.com/yawiii/ComfyUI-Prompt-Assistant), [ComfyUI-SUPIR](https://github.com/kijai/ComfyUI-SUPIR), [ComfyUI-to-Python-Extension](https://github.com/pydn/ComfyUI-to-Python-Extension), [ComfyUI_Comfyroll_CustomNodes](https://github.com/Suzie1/ComfyUI_Comfyroll_CustomNodes), [ComfyUI_IPAdapter_plus](https://github.com/cubiq/ComfyUI_IPAdapter_plus), [efficiency-nodes-comfyui](https://github.com/jags111/efficiency-nodes-comfyui), [sd-ppp](https://github.com/zombieyang/sd-ppp), [was-node-suite-comfyui](https://github.com/WASasquatch/was-node-suite-comfyui).

## See what yours do

I made [NodeSnitch](https://github.com/nytrek/nodesnitch) for this. It is a free extension that adds the same list to
ComfyUI, for the extensions that you have. It blocks nothing, makes no connections and needs no configuration.

If there is a mistake about your extension, [tell me](https://github.com/nytrek/nodesnitch/issues) and I will correct it.
