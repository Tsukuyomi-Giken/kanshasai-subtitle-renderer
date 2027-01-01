"""端口、署名、演出时长和字幕渲染器的文件清单。"""

# 关于页「图标绘制」和「主题设计」两行的署名。
ICON_ARTISTS = ("TsukijinH",)
THEME_DESIGNERS = ("归雁又回",)

DEFAULT_PORT = 17842

# 当前官方 Live 主时间轴总时长（约 55 分 38 秒），用于判断场次是否进行中。
LIVE_EVENT_DURATION_SECONDS = 3337.967
# 官方直播录像里，演出从第几秒开始。用于判断字幕按录像还是按演出计时，也用来把录像时间换算成演出时间。
BROADCAST_SHOW_START_SECONDS = 1792.3565

# 字幕渲染器的文件名、大小和 SHA-256，由 packaging/build_renderer.py --print-files 列出。
# 渲染器是放在程序旁边的脚本，控制台只提供与这里完全一致的文件。
RENDERER_SPECS = (
    ("abslink/adapters/w3c.js", 1562, "22d6a54526e04449b71f80779c9076a406759b3e497f64a753aed5e40ab3a548"),
    ("abslink/src/abslink.js", 12315, "61711a0d8101916fa1221ac661554dd34e92bd96b823e2e6d1e5d075b7520503"),
    ("abslink/src/types.js", 281, "2cdd1a53fd6cd9a3fd851826dd93fde26062bdc3822664deef387ebbfcca9b83"),
    ("default.woff2", 145972, "886929903707c5bb28b07cd2eed69921b3d5ef5c49c73a0dd1e187ebf6546a4c"),
    ("jassub.js", 12530, "67a1938f7a61027eb0466fb09c365879a71cc12e0d5f347a3587f55ae1ba36a7"),
    ("wasm/jassub-worker.js", 81547, "12ca6272aded3db1b4f8952ea06ef079bf4d701b032d737f59cbd26ec5e5059c"),
    ("wasm/jassub-worker.wasm", 1456078, "6ca4a64d0b7220edd5618a1087907cd3bc48f35a777570dc7e333f5b82052deb"),
    ("worker/color-conversions.js", 8294, "41ed4f8cebfbf58305b12bfba2a799a45886c5dd3b6f6efe69a4146d475c820f"),
    ("worker/renderers/2d-renderer.js", 5707, "ccb57cb617ab1d33d4ae51f1924a71f246f914db9234a16c54e3fe378e692b46"),
    ("worker/renderers/canvas-base.js", 5230, "e1c57b5c9cd0858474352644e8e8575dc6f0abc7bd83c1c4fe27a1b8ba5e7463"),
    ("worker/renderers/webgl-base.js", 3919, "85a14c8c8daee0a1c96d790a897f0273ecfae9e464b51fa91365923bee5cf9c0"),
    ("worker/renderers/webgl1-renderer.js", 17293, "7ddf6ecc64718cb5d897b3689c4b209648b73587b05d99c763d84653ca03ee47"),
    ("worker/renderers/webgl2-renderer.js", 13848, "ba8b99cc22f6d3618c969013807d2083739f60a10e8c2b8b316ca8b1f6da90e4"),
    ("worker/util.js", 813, "a141e8f9c7e57ced0cf1fe116b26bf2d98b286f787c653de51e43f5db67df192"),
    ("worker/worker.js", 13813, "26d70060ead963c5b2cb3e1dcc4049bb8c69981f9485c0ce3c2e6ce0c2d5f96a"),
)
