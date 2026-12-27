配置文件
================

类似 Vim 的 ``.vimrc`` 、Emacs 的 ``init.el`` ，feeluown 也有自己的配置文件 ``.fuorc`` 。

fuorc 文件是一个 Python 脚本，它位于 ``~/.fuorc`` ，我们可以在其中使用任意 Python 语法。
feeluown 启动时，第一步就是加载并解析该配置文件，结合 Python 的灵活性，意味着你可以对
feeluown 的行为进行完完全全的控制。通常，你可以在配置文件中作以下事情：

1. 配置选项
2. 功能定制


一个🌰
-----------------

一个 fuorc 文件示例::

  import os

  # 自定义配置
  config.THEME = 'dark'
  config.COLLECTIONS_DIR = '~/Dropbox/public/music'
  config.AUDIO_SELECT_POLICY = '>>>'


  # 一个小功能：切换歌曲时，发送系统通知
  def notify_song_changed(song):
      if song is not None:
          title = song.title_display
          artists_name = song.artists_name_display
          song_str = f'{title}-{artists_name}'
          os.system(f'notify-send "{song_str}"')

  when('app.playlist.song_changed', notify_song_changed)

  # 让编辑器识别这是一个 Python 文件
  #
  # Local Variables:
  # mode: python
  # End:
  #
  # vim: ft=python

配置选项
-------------

通用配置项如下

=======================    =========  ============    =========
名称                         类型        默认值           描述
=======================    =========  ============    =========
RPC_PORT                    ``int``    ``23333``      RPC 服务端口
PUBSUB_PORT                 ``int``    ``23334``      PUBSUB 服务端口
ALLOW_LAN_CONNECT           ``bool``   ``False``      是否可以从局域网连接 RPC 服务
THEME                       ``str``    ``auto``       auto/light/dark
COLLECTIONS_DIR             ``str``    ``''``         本地收藏所在目录
LOG_TO_FILE                 ``bool``   ``True``       将日志输出到文件中
AUDIO_SELECT_POLICY         ``str``    ``hq<>``       :class:`feeluown.media.Quality.SortPolicy`
VIDEO_SELECT_POLICY         ``str``    ``hd<>``       :class:`feeluown.media.Quality.SortPolicy`
NOTIFY_ON_TRACK_CHANGED     ``bool``   ``False``      切换歌曲时显示桌面通知
NOTIFY_DURATION             ``int``    ``3000``       桌面通知保留时长(ms)
PROVIDERS_STANDBY           ``list``   ``None``       候选歌曲提供方（默认：所有提供方）
OPENAI_API_KEY              ``str``    ``''``         OpenAI API Key
OPENAI_API_BASEURL          ``str``    ``''``         OpenAI API Base URL
OPENAI_MODEL                ``str``    ``''``         大模型名字
AI_RADIO_PROMPT             ``str``    ``...``        AI Radio 功能的 PROMPT
=======================    =========  ============    =========

播放视频或 MV 时，支持独立选择音轨的插件可以实现 ``SupportsVideoMultiQualityV2``，
从 ``audio_policy`` 参数获取 ``AUDIO_SELECT_POLICY``。
视频清晰度仍由 ``VIDEO_SELECT_POLICY`` 控制。旧插件无需修改。

实验特性的配置项

=============================    =========  ============    =========
名称                              类型        默认值           描述
=============================    =========  ============    =========
ENABLE_WEB_SERVER                ``bool``    ``False``      开启 WEB 服务
WEB_PORT                         ``int``     ``23332``      WEB 服务端口
ENABLE_MCP_SERVER                ``bool``    ``False``      开启 MCP 服务
MCP_PORT                         ``int``     ``23335``      MCP 服务端口
ENABLE_INTERNAL_AI_CLIENT        ``bool``    ``False``      启用内置 AI 助手和 AI 电台
ENABLE_NEW_HOMEPAGE              ``bool``    ``False``      开启新版主页
ENABLE_MV_AS_STANDBY             ``bool``    ``True``       使用 MV 作为歌曲资源
PLAYBACK_CROSSFADE               ``bool``    ``False``      开启淡入淡出
PLAYBACK_CROSSFADE_DURATION      ``int``     ``500``        淡入淡出持续时间
ENABLE_YTDL_AS_MEDIA_PROVIDER    ``int``     ``False``      使用 YTDL 作为媒体资源提供方
YTDL_RULES                       ``list``    ``None``       YTDL 的命中规则
=============================    =========  ============    =========

MPV 播放器配置项 (使用 MPV 做为播放引擎时生效)

====================       =========  ============    =========
名称                         类型        默认值           描述
====================       =========  ============    =========
MPV_AUDIO_DEVICE            ``str``    ``auto``       MPV 播放设备
====================       =========  ============    =========

你可以查看下述函数的源代码来查看完整列表。

.. autofunction:: feeluown.app.config.create_config


用外部助手控制播放和编排电台
------------------------------------

从 5.2 起，macOS 和 Windows 官方桌面包已包含 MCP 服务。通过 pip 安装的用户可用
``feeluown[mcpserver]`` 补装依赖。服务默认关闭，无需配置内置 AI 助手。
在 ``~/.fuorc`` 中开启服务，保留默认的本机监听设置::

    config.ENABLE_MCP_SERVER = True
    config.ALLOW_LAN_CONNECT = False

重启 FeelUOwn，使用支持 Streamable HTTP 且能访问本机的 MCP 客户端连接
``http://127.0.0.1:23335/mcp`` 。只连接信任的客户端，服务也提供播放器控制和曲库访问工具。

客户端连接后，音源和码率右侧会显示 ``MCP`` 标记。窗口较窄时，标记紧跟音源名称。
实心圆表示连接或请求仍在进行，空心圆表示最近一分钟内有过访问。
客户端主动结束会话后，该会话的标记立即清除。只开启服务不会显示标记。

连接后就能搜索和控制播放，无需安装 Skill。可以在同一次对话里试试下面几个操作。

1. 「搜一下王菲的《梦中人》。」助手只展示搜索结果。
2. 「播放第一首。」助手点播刚才列出的第一首歌。
3. 「暂停一下。」然后说「接着播」，从刚才的位置继续听。

如果客户端支持 Skill，可以加载完整的
`skills/feeluown 目录 <https://github.com/feeluown/FeelUOwn/tree/master/skills/feeluown>`_ 。
入口文件 ``SKILL.md`` 说明如何搜索、点播和管理队列。编排电台时，助手再按需读取
``references/radio.md`` 。

试着说「这首别切，接着排五首适合坐夜车的歌」。助手先用 ``radio_get_state`` 读取状态，
再用 ``radio_apply`` 提交节目。关掉对话后，播放器会按顺序播完并停止。
另一个已连接的对话也能读取本次电台最近的 50 条记录，按实际听过的歌调整后续安排。

开台会切换到电台模式。当前歌曲继续播放，原来的待播歌曲会被节目单替换，不会另存一份。
调台只替换还没播的部分。想提前结束时，可以在播放队列上方点击「结束电台」。

开台后，从播放队列上方或系统托盘菜单打开「桌面电台卡片」，就能看到当前歌曲的
选曲理由和接下来三首歌。拖动卡片可以移动它，拖动右下角可以缩放。卡片会记住位置和大小。
也可以按 Ctrl++ 放大、Ctrl+- 缩小、Ctrl+0 恢复默认大小（macOS 用 ⌘ 代替 Ctrl）。
按 Esc 或点击右上角的 × 隐藏卡片，播放会继续。

「喜欢」和「多来点这种」会记在本次电台的收听记录里，再点一次可撤销。
下次请助手调台时，它可以读取这些反馈来选歌。点击「不想听」还会立即跳到下一首。
这些操作不会修改本地收藏或音乐平台上的偏好。


内置 AI 助手配置
------------------

内置 AI 助手和 AI 电台默认关闭。即使已配置 API Key，FeelUOwn 也会跳过内置客户端的
初始化，隐藏侧栏、首页、播放队列和设置中的相关入口。通过 MCP 使用外部助手不受影响。

从 5.2 起，macOS 和 Windows 官方桌面包不再包含内置 AI 客户端所需的依赖。
如需使用内置助手，请通过 Python 安装 FeelUOwn 并选用 ``ai`` 可选依赖。
如果是通过 pipx 安装的 FeelUOwn，可以这样补装依赖::

    pipx inject feeluown 'langchain[openai]>=1.0'

安装依赖后，在 ``~/.fuorc`` 中添加以下配置并重启 FeelUOwn::

    config.ENABLE_INTERNAL_AI_CLIENT = True

首次使用时，还需配置兼容 OpenAI 接口的服务地址、API Key 和模型。以 DeepSeek 为例，
在 ``~/.fuorc`` 中添加以下三项。

.. code:: python

    # deepseek
    config.OPENAI_API_BASEURL = 'https://api.deepseek.com'
    config.OPENAI_MODEL = 'deepseek-chat'
    config.OPENAI_API_KEY = '---API KEY---'

    # import os

    # 豆包
    # config.OPENAI_API_BASEURL = 'https://ark.cn-beijing.volces.com/api/v3'
    # config.OPENAI_MODEL = 'ep-20250202091715-vwjw2'
    # config.OPENAI_API_KEY = os.environ.get('ARK_API_KEY', '')

    # kimi
    # config.OPENAI_API_BASEURL = 'https://api.moonshot.cn/v1'
    # config.OPENAI_MODEL = 'moonshot-v1-8k'
    # config.OPENAI_API_KEY = os.environ.get('MOONSHOT_API_KEY', '')


功能定制
--------------

feeluown 使用 Python 的 exec 方法来加载（执行）配置文件。执行时，
会暴露 ``config`` 对象和部分函数（如 ``add_hook``, ``rm_hook`` 等）到这个作用域中。
通过 ``add_hook`` （这个函数有个别名是 ``when`` ），你可以对程序大部分事件进行监听。

常见的事件有

1. ``app.player.metadata_changed`` 歌曲元信息变化时（通常发生于歌曲切换时）
2. ``app.initialized`` 应用初始化完毕（未启动）
3. ``app.started`` 应用已经启动
4. ``app.ui.songs_table.about_to_show_menu`` 右键显示歌曲菜单

你可以参考示例 `cosven-fuorc <https://github.com/cosven/rcfiles/blob/master/fuorc>`_

函数
~~~~~~~~

函数的文档可以参考

.. autofunction:: feeluown.fuoexec.add_hook
.. autofunction:: feeluown.fuoexec.rm_hook
.. autofunction:: feeluown.fuoexec.source
