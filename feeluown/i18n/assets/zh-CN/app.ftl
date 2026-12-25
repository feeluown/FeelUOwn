### Locallication for FeelUOwn

# Common translation
# This is for common buttons, like:
# minimize, fullscreen, close, e.g.
# ----------------------------------------
minimize-window = 最小化
fullscreen-window = 窗口全屏
playlist = 播放列表
recently-played = 最近播放
unknown = 未知
description = 简介

-error = 错误
-info = 提示
-warn = 警告
error = { -error }
info = { -info }
warn = { -warn }

## Resource provider, like ytmusic, spotify, e.g.
-provider = { $capitalization ->
   *[any] { $plural ->
       *[any] 资源提供方
    }
}

# Tab name, commonly used
# ----------------------------------------
-track = { $capitalization ->
   *[any] 歌曲
}
track = { -track }

## Note: this is for playlists from online providers
## while { playlist } is for tracks play queue.
-track-list = { $plural ->
   *[any] 歌单
}
track-list = { -track-list }

-album = { $capitalization ->
   *[any] 专辑
}
album = { -album }
video = 视频

## can be the singer, artist, or musician.
-musician = { $capitalization ->
   *[any] 歌手
}
musician = { -musician }

# feeluown.alert
# ----------------------------------------

## hostname: [string] hostname of the URL, or 'none'
connection-timeout = { $hostname ->
    [none] 连接超时
    *[other] 连接 '{ $hostname }' 超时
}，请检查你的网络或者代理设置

## hostname: [string] hostname of the URL
## proxy: [string] the HTTP proxy URL or 'none'
media-loading-failed =
    无法播放来自 { $hostname } 的资源，{ $proxy ->
    [none] HTTP 代理未设置
    *[others] HTTP 代理为{$proxy}
}（注：播放引擎无法使用系统代理）

# feeluown.version
# ----------------------------------------
new-version-found = 检测到新版本 { $latestVer }，当前版本为 { $currentVer }
already-updated = 当前已经是最新版本: { $latestVer }

# feeluown.local
# ----------------------------------------
local-tracks-scan-finished = 本地音乐扫描完毕
# feeluown.local.provider
# ----------------------------------------
local-tracks = 本地音乐

# feeluown.gui.tips
# ----------------------------------------

tips-osdlyrics = 你知道 FeelUOwn 可以配合 osdlyrics 使用吗?
tips-show-more-tips = 在搜索框输入“>>> app.tips_mgr.show_random()”查看更多 Tips
tips-album-original-image = { -album }图片上右键可以查看原图哦 ~
tips-track-drag-to-playlist = 可以拖动{ -track }来将{ -track }添加到歌单呐！
tips-common-tooltip = 鼠标悬浮或右键常有惊喜 ~
tips-watch-mode = 开启 watch 模式一边看 MV，一边工作学习香不香？

## shortcut: the shortcut key
tips-search-shortcut = 搜索快捷键是 { $shortcut }

## note: $user is passed with prefix '@'
thanks-contributor = 感谢 { $user } 的贡献 :)

# feeluown.gui.watch
# ----------------------------------------
picture-in-picture = 画中画
hide-picture-in-picture = 退出{ picture-in-picture }

# feeluown.gui.components
# %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

# feeluown.gui.components.avatar
# ----------------------------------------
add-profile = 添加账号
select-profile = 选择账号
switch-profile = 切换账号

## profiles: profiles' name conjucted by a comma
## profileCount: amount of profiles
profiles-tooltip = 账号：{ $profileCount ->
    [0] 无
    *[other] { $profiles }
}

# feeluown.gui.components.btns
# ----------------------------------------
lyric-button = 词
watch-mode-tooltip =
    开启 watch 模式时，播放器会优先尝试为{ -track }找一个合适的{ video }来播放。
    最佳实践：开启 watch 的同时建议开启{ video }的{ picture-in-picture }模式。
standby-providers-label = 备选来源：
standby-providers-placeholder = * 或 netease,qqmusic（空 = 禁用）
local-liked-tracks = “本地收藏”
local-liked-tracks-add = 添加到{ local-liked-tracks }
local-liked-tracks-remove = 从{ local-liked-tracks }中移除
local-liked-tracks-added = 已添加到{ local-liked-tracks }
local-liked-tracks-removed = 已从{ local-liked-tracks }移除

show-track-movie = 展示{ video }画面

# feeluown.gui.components.collections
# ----------------------------------------
-track-collection = { $capitalization ->
    [uppercase] 收藏集
   *[lowercase] 收藏集
}
track-collection = { -track-collection }
remove-this-collection = 删除此{ -track-collection }

# feeluown.gui.components.line_song
# ----------------------------------------
play-stage-prepare-track-url = 正在获取{ -track }播放链接...
play-stage-prepare-track-url-fallback = 尝试寻找备用播放链接...
play-stage-prepare-track-metadata = 尝试获取完整的{ -track }元信息...
play-stage-prepare-track-loading = 正在加载{ -track }资源...
play-stage-prepare-movie-url = 正在获取音乐的{ video }播放链接...

# feeluown.gui.components.menu
# ----------------------------------------
play-track-movie = 播放 MV
track-missing-album = 该{ -track }没有{ album }信息
track-missing-movie = 该{ -track }无 MV
track-search-similar = 搜索相似资源
track-show-artist = 查看{ musician }
track-show-album = 查看{ album }
track-enter-radio = { -track }电台
track-show-detail = { -track }详情

track-playlist-add = 加入到{ -track-list }
track-playlist-add-succ = 已加入到{ $playlistName }✅
track-playlist-add-fail = 加入到{ $playlistName } 失败 ❌

track-movie-missing = 该{ -track }无 MV

menu-ai-prompt =
    你是一个音乐播放器助手。
    【填入你的需求】
    { -track }信息如下 -> { -track }名：{ $songTitle }, 歌手名：{ $songArtists }
menu-ai-button = AI
menu-ai-copy-prompt = 复制 AI Prompt
menu-ai-copy-prompt-succeed = 已经复制到剪贴板

# feeluown.gui.components.nowplaying
# ----------------------------------------
track-movie-play-tooltip = 播放{ -track }MV
track-album-release-date = { -album }{ release-date }：{ $releaseDate }

# feeluown.gui.components.player_playlist
# ----------------------------------------
fm-radio-current-song-dislike = 不想听
track-playlist-remove = 从{ playlist }中移除

track-provider-blacklist-add = 加入{ -provider }的黑名单
track-provider-blacklist-adding = 正在加入黑名单，请稍等...
track-provider-blacklist-add-succ = 已加入黑名单
track-provider-blacklist-add-fail = 加入黑名单失败

track-radio-mode-remove-latest = FM 模式下，如果当前{ -track }是最后一首歌，则无法移除。请稍后再尝试移除

# feeluown.gui.components.playlist_btn
# ----------------------------------------
playlist-queue = 队列
mcp-active = MCP 客户端正在访问播放器
mcp-recent = 最近 1 分钟内有 MCP 客户端访问过播放器
playlist-recent = 最近播放
playlist-empty = 队列为空
playlist-recent-empty = 暂无播放记录
playlist-show = 显示当前{ playlist }
playlist-hide = 收起播放列表

# feeluown.gui.components.search
# ----------------------------------------

track-search = 搜索“{ $keyword }”

## providerCount: count of content providers.
track-searching = 正在搜索 { $providerCount }个{ -provider }...

## providerName: name of the content provider
track-search-error = 搜索 { $providerName } 的资源出错：{ $errorMessage }
track-search-result-empty = 搜索 { $providerName } 的资源，提供方无结果

## resultCount: amount of valid results
## timeCost: seconds cost for searching, floating number
track-search-done = 搜索完成，共有 { $resultCount } 个有效的结果，花费 {
   NUMBER($timeCost, minimumFractionDigits: 2, maximumFractionDigits: 2)
}s

# feeluown.gui.components.song_tag
# ----------------------------------------
# This is for missing track fallback,
# when you cannot play original track due to copyright issues, e.g.

music-source = 音乐来源
track-smart-standby = 智能替换
track-unknown-source = 未知来源

track-fallback-to-standby = 使用 { $standby } 替换当前{ -track }
track-fallback-failed = 提供方 “{ $providerName }” 没有找到可用的相似{ -track }

# feeluown.gui.widgets
# %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

# feeluown.gui.widgets.ai_chat
# ----------------------------------------
ai-chat-input-placeholder = 和助手聊聊
ai-chat-send-button = 发送

# feeluown.gui.widgets.cover_label
# ----------------------------------------
show-original-image = 查看原图

# feeluown.gui.widgets.img_card_list
# ----------------------------------------
remove-action = 移除
remove-action-video = { remove-action }视频
remove-action-playlist = { remove-action }{ -track-list }
remove-action-musician = { remove-action }{ -musician }
remove-action-album = { remove-action }{ -album }

## releaseDate: [date, datetime] datetime when album was published
## trackCount: [int] amount of tracks in this album
album-release-date = { $trackCount ->
    [0] { DATETIME($releaseDate, year: "numeric", day: "numeric", month: "numeric") }
    *[other] { DATETIME($releaseDate, year: "numeric", day: "numeric", month: "numeric") } { $trackCount }首
}

# feeluown.gui.widgets.labels
# ----------------------------------------
error-message-prefix = { -error }：
info-message-prefix = { -info }：

# feeluown.gui.widgets.selfpaint_btn
# ----------------------------------------
configuration-button = 配置
discovery = 发现
homepage = 主页
calender = 日历
top-list = 排行榜
favorites = 收藏
hot = 热门
emoji-expression = 表情

# feeluown.gui.widgets.songs
# ----------------------------------------
track-source = 来源
track-duration = 时长

# feeluown.gui.widgets.tabbar
# ----------------------------------------

## Albums containting this track
track-contributed-albums = 参与作品

# feeluown.gui.widgets.magicbox
# ----------------------------------------
search-box-placeholder = 搜索{ -track }、歌手、{ -album }、用户
search-box-tooltip =
    直接输入文字可以进行过滤，按 Enter 可以搜索
    输入 >>> 前缀之后，可以执行 Python 代码
    输入 “==> 执迷不悔 | 王菲”，可以直接播放{ -track }
    输入 # 前缀之后，可以过滤表格内容
    输入 “> snow” 看飘雪，输入 “> fireworks” 放烟花，再按回车可重播
search-box-ai-chat-hint = 输入 “=== 下雨天听点啥？”，可以和 AI 互动
search-box-ai-chat-unavailable = AI 聊天功能不可用
search-box-play-track = 尝试播放：{ $song }
search-box-play-track-ill-formed = 你输入的内容需要符合格式：“{ -track }标题 | 歌手名”

# feeluown.gui.widgets.settings
# ----------------------------------------
app-config = 应用配置
save-config = 保存
search-providers = 搜索来源
ai-radio-prompt = AI 电台 (提示词)
network = 网络
player = 播放器

# feeluown.gui.widgets.login
# ----------------------------------------
cookies-dialog-login-button  = 登录
cookies-dialog-web-login-btn = 使用 FeelUOwn 内置浏览器登录
cookies-dialog-chrome-btn    = 从 Chrome 中读取 Cookie
cookies-dialog-firefox-btn   = 从 Firefox 中读取 Cookie
cookies-dialog-edge-btn      = 从 Edge 中读取 Cookie

cookies-dialog-tutorial =
    FeelUOwn 提供了几种登录第三方音乐平台的方式，
    <span style='color:red'>任选一种即可</span>。<br/><br/>
    如果你已经在常用浏览器上登录了第三方平台，可以优先选择“读取 Cookie”方式登录。
    其它情况，推荐使用“{ cookies-dialog-web-login-btn }”方式登录（你需要安装 pyqt webengine 才可使用）。
    当然，如果你知道如何手动拷贝 Cookie，你可以先拷贝 Cookie，然后点击“登录”。

cookies-dialog-placeholder =
    请从浏览器中复制 Cookie！

    你可以拷贝一个请求的 Cookie Header，格式类似 key1=value1; key2=value2
    你也可以填入 JSON 格式的 Cookie 内容，类似 {"{"}"key1": "value1", "key2": "value2"{"}"}

cookies-parse-fail    = 使用 { $parser } 解析器解析失败，尝试下一种
cookies-parse-success = 使用 { $parser } 解析器解析成功

cookies-save-user-info        = 保存用户信息到 FeelUOwn 数据目录
cookies-loading-existing-user = 正在尝试加载已有用户...

# feeluown.gui.widgets.table_toolbar
# ----------------------------------------
play-all-button = 播放全部
play-all-button-fetching = 获取所有歌曲...
play-all-button-fetch-done = { play-all-button-fetching } 完成

album-filter-all = 所有{ -album }
album-filter-standard = 标准
album-filter-singular-or-ep = 单曲与EP
album-filter-live = 现场
album-filter-compilation-retrospective = 合辑/精选辑

# feeluown.gui.widgets.meta
# ----------------------------------------

## dateTime: [date, datetime]
## https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/DateTimeFormat
meta-created-at =
    🕛 创建于
    <code style="font-size: medium">
        { DATETIME($dateTime, year: "numeric", day: "numeric", month: "numeric") }
    </code>
meta-updated-at =
    🕛 更新于
    <code style="font-size: medium">
        { DATETIME($dateTime, year: "numeric", day: "numeric", month: "numeric") }
    </code>
meta-released-at =
    🕛 发布于
    <code style="font-size: medium">
        { DATETIME($dateTime, year: "numeric", day: "numeric", month: "numeric") }
    </code>

## songsCount: [int] number of songs, -1 for unknown
meta-amount-songs = { $songsCount ->
    [-1] 未知
    [0] 无歌曲
    *[other] <code style="font-size: medium">{ $songsCount }</code> 首歌曲
}

# feeluown.gui.widgets.volume_button
# ----------------------------------------
volume-button-tooltip = 调整音量

# feeluown.gui.widgets.playlists
# ----------------------------------------
track-list-remove = 删除此{ -track-list }

# status: [string], 'succ' for success, 'fail' for failure
playlist-add-track = 添加{ -track }到{ playlist }{ $status ->
    [succ] 成功
   *[fail] 失败
}

# feeluown.gui.widgets.provider
# ----------------------------------------
logged = 已登录

# feeluown.gui.widgets.progress_slider
# ----------------------------------------
drag-to-seek-progress = 拖动调节进度

# feeluown.gui.widgets.songs
# ----------------------------------------
add-to-playlist = 添加到播放队列
remove-from-playlist = 移除{ -track }

# feeluown.gui.uimain
# %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

# feeluown.gui.uimain.ai_chat
# ----------------------------------------
ai-chat-header = AI 助手
ai-chat-new = 新的对话
ai-chat-open-sidebar = 打开侧边栏
ai-chat-artifact-songs = { $count } 首歌曲
ai-chat-artifact-open = 打开
ai-chat-artifact-sidebar-title = 歌曲列表
ai-chat-link-search = 搜索歌曲
ai-chat-link-play = 播放
ai-chat-link-copy = 复制链接
ai-chat-song-match-failed = 没有找到可播放的匹配歌曲
ai-chat-stream-thinking = AI 正在思考
ai-chat-stream-writing = AI 正在生成回复
ai-chat-stream-tool = AI 正在使用工具：{ $tool }
ai-chat-stream-failed = AI 回复失败
ai-chat-tool-called = 已调用工具：{ $tool }
ai-chat-tool-args = 参数：{ $args }
ai-chat-tool-output = 输出：{ $output }

ai-radio-title = AI 电台
ai-radio-active-status = AI 电台：开启
ai-radio-activate-tooltip = 开启 AI 电台
ai-radio-config = 电台配置
ai-radio-config-preferences = 偏好
ai-radio-config-avoidances = 想避免
ai-radio-config-notes = 近期反馈
ai-radio-config-empty = 暂无
ai-radio-activated = AI 电台已开启
ai-radio-deactivated = AI 电台已关闭
ai-radio-input-placeholder = 告诉 AI 接下来想听什么...
ai-radio-instruction-updated = 已更新 AI 电台推荐要求
ai-radio-candidates-clearing = 正在清理电台候选歌曲
ai-radio-candidates-cleared = 电台候选歌曲已清空
ai-radio-candidates-kept = 已保留电台候选歌曲
ai-radio-candidates-requesting = 正在请求 { $count } 首歌曲建议
ai-radio-candidates-matching = 正在匹配：{ $title }
ai-radio-candidates-adding = 正在添加 { $count } 首电台候选歌曲
ai-radio-candidates-updated = 电台候选歌曲已更新：{ $count } 首
ai-radio-candidates-update-failed = 电台候选歌曲更新失败
ai-radio-preview-loading = 正在获取电台歌曲...
ai-radio-preview-failed = AI 推荐歌曲失败...
fm-candidate-badge = 候选

# feeluown.gui.components.curated_radio
radio-program-title = 电台节目
radio-program-remaining = 还剩 { $count } 首
radio-program-minutes = 约 { $minutes } 分钟
radio-program-finite = 播完停止
radio-program-last = 最后一首 · 播完停止
radio-program-ended = 电台已结束
radio-program-next = 下一首　{ $title } · { $artist }
radio-program-stop = 结束电台
radio-card-title = 桌面电台卡片
radio-card-hide = 隐藏卡片，继续播放
radio-card-live = 直播中
radio-card-paused = 已暂停
radio-card-loading = 加载中
radio-card-like = 喜欢
radio-card-dislike = 不想听
radio-card-more = 多来点这种
radio-card-saved = 已记录
radio-card-like-hint = 标记为本次电台喜欢的歌曲，再点一次可撤销
radio-card-dislike-hint = 记录这首歌不想听，并立即跳过
radio-card-more-hint = 记录这首歌，供助手下次调台时参考。再点一次可撤销
radio-card-next = 接下来

# feeluown.gui.uimain.player_bar
# ----------------------------------------
album-released-at = 专辑发行日期：{ $released }

# feeluown.gui.uimain.playlist_overlay
# ----------------------------------------
playlist-clear = 清空{ playlist }
jump-to-playing-track = 跳转到当前{ -track }

song-radio-mode = 自动续歌
song-radio-mode-empty-playlist = 播放队列为空，不能激活“{ song-radio-mode }”功能
song-radio-mode-activated = “{ song-radio-mode }”功能已激活

playback-mode = 播放模式
playback-mode-change = 修改{ playback-mode }
playback-mode-single-repeat = 单曲循环
## play songs in original order, on end stop playing
playback-mode-sequential = 顺序播放
## play songs in original order, on end back to the first
playback-mode-loop = 循环播放
## play songs in random order
playback-mode-random = 随机播放

# feeluown.gui.uimain.lyric
# ----------------------------------------
lyric-not-available = 未找到可用歌词
lyric-display-mode = 展示模式
lyric-mode-classic = 经典歌词
lyric-mode-mini = 迷你
lyric-mode-multiline = 多行歌词
lyric-comments = 歌曲评论
lyric-comments-show = 显示评论
comments-sort-hot = 最热
comments-sort-recommended = 推荐
comments-sort-latest = 最新
comments-refresh = 刷新
comments-close = 关闭评论
comments-no-song = 播放歌曲后查看评论。
comments-unavailable = 当前音乐来源不支持歌曲评论。
comments-sort-unavailable = 当前音乐来源仅支持默认热评，无法按此方式排序。
comments-loading = 正在加载评论…
comments-empty = 暂无评论。
comments-load-failed = 评论加载失败，请点击刷新重试。
lyric-hide = 隐藏桌面歌词
lyric-background-color = 背景颜色
lyric-text-color = 文字颜色
lyric-font = 字体
lyric-show-bilingual = 双语歌词
lyric-window-auto-resize = 大小自动

# feeluown.gui.uimain.nowplaying_overlay
# ----------------------------------------
nowplaying-title = 正在播放
nowplaying-back = 返回音乐库
nowplaying-mini = 切换到小窗
nowplaying-pin = 窗口置顶
nowplaying-more = 更多操作
nowplaying-cover = 封面
nowplaying-idle = 还没有播放歌曲
nowplaying-larger = 放大歌词
nowplaying-smaller = 缩小歌词
nowplaying-reset = 恢复默认字号
nowplaying-watch = 观看模式
nowplaying-follow = 回到当前
nowplaying-seek = 双击从这里播放
similar-tracks = 相似{ -track }
track-hot-comments = 热门评论
movie-mode-exit = 退出视频模式

# feeluown.gui.uimain.sidebar
# ----------------------------------------
-local-favorites = 本地收藏集
local-favorites = { -local-favorites }

collections-header-tooltip =
    我们可以在本地建立『{ -track-collection }』来收藏自己喜欢的音乐资源

    每个{ -track-collection }都以一个独立 .fuo 文件的存在，将鼠标悬浮在{ -track-collection }上，可以查看文件所在路径。
    新建 fuo 文件，则可以新建{ -track-collection }，文件名即是{ -track-collection }的名字。

    手动编辑 fuo 文件即可编辑{ -track-collection }中的音乐资源，也可以在界面上拖拽来增删{ -track }。
ai-configure-tooltip =
    请安装 feeluown[ai] 并在配置文件中设置
    config.ENABLE_INTERNAL_AI_CLIENT = True
    config.OPENAI_API_KEY = "sk-xxx"
    config.OPENAI_API_BASEURL = "https://example.com/v1"
    config.OPENAI_MODEL = "模型名称"

collection-id = ID
collection-title = 标题

## collectionName: [string] title/name of the collection
collection-already-exists = { -track-collection } '{ $collectionName }' 已存在
collection-confirm-remove = 确认删除{ -track-collection } '{ $collectionName }' 吗？

# feeluown.gui.uimain.toolbar
# ----------------------------------------
-search-bar = 搜索框
search-bar-show = 显示{ -search-bar }
search-bar-hide = 关闭{ -search-bar }

# feeluown.gui.uimain.provider_bar
# ----------------------------------------
my-favorite-button = { my-favorite-title }
my-playlists = { -track-list }列表
my-tracks = 我的音乐
provider-unknown-tooltip = 当前{ -provider }未知
fold-top-tooltip = { fold-collapse }/{ fold-expand } “主页和{ -local-favorites }” 功能

## providerName: [string] name of the provider
provider-recommended-page-enter = 点击进入 { $providerName } 推荐页

provider-custom-ui-missing = 当前的{ -provider }未注册其 UI

## Note: this can also be due to missing of logged user
playlist-create-unsupported = 当前的{ -provider }不支持创建{ -track-list }
## providerName: [string] name of the provider
playlist-remove-unsupported = { -provider } { $providerName } 不支持删除歌单

## playlistTitle: [string]
## errorMessage: [string]
playlist-create-succed = 创建{ -track-list } '{ $playlistTitle}' 成功
playlist-create-failed = 创建{ -track-list } '{ $playlistTitle}' 失败: { $errorMessage }
playlist-remove-succed = 删除{ -track-list } '{ $playlistTitle}' 成功
playlist-remove-failed = 删除{ -track-list } '{ $playlistTitle}' 失败

playlist-remove-confirm = 确认删除歌单 '{ $playlistTitle }' 吗？

playlist-name = { -track-list }名

# feeluown.gui.pages.song_explore
# ----------------------------------------
track-lyrics = 歌词
track-start-play = 播放
track-webpage-url-copy = 复制网页地址
track-belongs-album = 所属{ -album }
release-date = 发行日期
track-genre = 曲风

## url: [string]
track-webpage-url-copied = 已经复制：{ $url }

## providerName: [string]
## This happens if user uninstalled a plugin, or modified
## their collections by hand, e.g.
track-source-provider-missing = 没有相应的{ -provider } { $providerName }

error-message-template =
    <p style="color: grey; font: small;">该提供方暂不支持{"{"}feature{"}"}。
    <br/> 给它实现一下 { $interface } 接口来支持该功能吧 ~
    </p>
find-similar-tracks = 查看{ similar-tracks }
track-view-comments = 查看{ -track }评论

# feelown.gui.pages
# %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

# feeluown.gui.pages.coll_mixed
# ----------------------------------------
-music-library = 音乐库
music-library = { -music-library }

music-library-empty = { -music-library }暂无收藏，快去添加一些吧！
collection-is-empty = 该{ -track-collection }暂无内容，快去添加一些吧！

## item: [string]
remove-item-succeed = 移除 { $item } 成功

# feeluown.gui.pages.homepage
# ----------------------------------------
fold-expand = 展开
fold-collapse = 收起
fold-tooltip = { fold-expand }/{ fold-collapse }

recommended-playlist = 推荐歌单
festival-auto = 节日当天自动显示节日装饰
festival-christmas = 圣诞快乐
festival-new-year = { $year } 新年快乐
festival-midnight = 这首歌的 { $time }，刚好是 { $year } 年的第一秒。
recommended-daily-playlist = 每日推荐
recommended-feelin-lucky = 随便听听
recommended-videos = 瞅瞅
recommended-videos-missing = 暂无推荐{ video }

# feeluown.gui.pages.my_dislike
# ----------------------------------------

## providerName: [string] name of the provider
## resType: [string] 'unknown', 'dislike'
provider-unsupported = 当前{ -provider }（{ $providerName}）不支持展示{ $resType ->
    [dislike] 不喜欢的{ -track }
    *[unknown] 未知类型资源
}

# feeluown.gui.pages.my_fav
# ----------------------------------------

## providerName: [string] name of the provider
## mediaType: [string] can be one of:
##    track
##    album
##    singer
##    playlist
##    video
provider-missing-favorite = 当前{ -provider }（{ $providerName }）不支持获取 收藏的{ $mediaType ->
    [track] { -track }
    [album] { album }
    [singer] { musician }
    [playlist] { -track-list }
    [video] { video }
   *[other] 内容
}
provider-unknown-cannot-view = 当前{ -provider }未知，无法浏览该页面
my-favorite-title = 我的收藏

# feeluown.gui.pages.recommendation
# ----------------------------------------
music-blacklisted = 音乐黑名单

## Similar to Spotify Radio
-music-radio-radar = 红心雷达
music-radio-radar = { -music-radio-radar }
music-radio-radar-activated = { -music-radio-radar }已激活
## Generate Radio stream based on the new track
music-radio-radar-changed = { -music-radio-radar }已切换
## Find music recommendations
music-discovery = 发现音乐
## 每日推荐歌单
music-customized-recommendation = 每日推荐{ -track-list }

# feeluown.gui.pages.provider_home
# ----------------------------------------
provider-liked-music = 我的音乐
provider-playlist-list = { -track-list }列表

# feeluown.gui.pages.toplist
# ----------------------------------------
# ref: provider-unknown-cannot-view
# ref: top-list

# feeluown.gui.pages.model
# ----------------------------------------
provider-unsupported-fetch-artist-contributed-works =
    { -provider }不支持获取{ -musician }贡献过的{ -album }
provider-unsupported-fetch-artist-works =
    { -provider }不支持获取{ -musician }{ -album }
provider-unsupported-fetch-artist = { -provider }不支持获取{ -musician }{ -track }
provider-unsupported-fetch-album = { -provider }不支持获取{ -album }{ -track }
provider-unsupported-fetch-playlist = { -provider }不支持获取{ -track-list }{ -track }

## songTitle: [string]
track-playlist-remove-succ = 移除{ -track } { $songTitle } 成功
track-playlist-remove-fail = 移除{ -track } { $songTitle } 失败

# feeluown.gui.tray
# ----------------------------------------

## action: [string] "show", "hide"
## Show and focus app main window after hide to tray
tray-main-window-action = { $action ->
    [show] 激活
   *[hide] 隐藏
}主窗口

## action: [string] "play", "pause"
tray-toggle-playpause = { $action ->
    [pause] 暂停
    *[play] 播放
}

tray-skip-track-next = 下一首
tray-skip-track-prev = 上一首

tray-show-mini = 显示小窗
tray-desktop-lyrics = 桌面歌词
tray-quit-application = 退出

# feeluown.player
# %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

# feeluown.player.fm
# ----------------------------------------
track-radio-not-enough = 电台返回{ -track }不足，退出 FM 模式

# feeluown.player.playlist
# ----------------------------------------
## errorMessage: [string]
track-url-fetch-failed = 获取{ -track }链接失败: { $errorMessage }

-music-video = 音乐视频
track-fallback-music-video = 使用{ -music-video }作为其播放资源 ✅
track-fallback-no-music-video = 未找到可用的{ -music-video }资源 🙁

music-video-not-avaliable = 未找到可用的{ -music-video }资源

playback-url-unavailable = 没有可用的播放链接

## standby: [string] standby provider for this resource
## track: the target track to play
track-standby-try = { $track } 无可用的播放资源, 尝试寻找备用{ -track }...
track-standby-found = 在 { $standby } 平台找到 { $track } 的备用{ -track } ✅
track-standby-unavailable = 未找到 { $track } 的备用{ -track }

track-skip-to-next = 未找到可用的播放链接，播放下一首...

# feeluown.gui.page_containers
# %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%

# feeluown.gui.page_containers.table
# ----------------------------------------

## errorMessage: [string]
provider-missing-feature = { -provider(capitalization: "uppercase") }不支持该功能: { $errorMessage }
provider-network-error = 请求失败: { $errorMessage }

## Proxy detection alert
## $proxyInfo: proxy settings description
proxy-detected = 检测到系统代理: { $proxyInfo }
proxy-not-detected = 未检测到代理
proxy-click-to-refresh = 点击刷新
