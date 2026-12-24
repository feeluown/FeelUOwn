---
name: feeluown
description: Search music and control a connected FeelUOwn (fuo) player via MCP. Use for finding songs, artists, albums or playlists, playing a selection, pausing or resuming, inspecting the queue, and curating or adjusting radio programs in FeelUOwn.
---

# FeelUOwn

Use the user's connected FeelUOwn MCP server. If it is unavailable, explain
that playback needs a connection to the player. Respond in the user's language.

## Choose the action

- “搜一下” means search only. For recommendations alone, suggest music in chat.
- “播第二首” after a search refers to the second result you showed. Reuse that
  exact track. “电台刚才播的第二首” refers to actual listening history.
- “暂停” pauses even during a radio program. “接着播” after a pause resumes
  the current track. If unclear, check `player_status()` first. A stopped
  player needs a track to start. Ask what to play if the context gives no target.
- For “开个电台”, “这首别切，接着排五首”, “后面换成纯音乐”, “结束电台” or
  questions about a program's history, read [the radio guide](references/radio.md).
  Starting a program replaces the upcoming queue.

## Search and play

1. Get source IDs from `library_list_providers()`. Respect the user's chosen
   source. Use `provider_search(provider_id, keyword, type_in="song", limit=5)`
   for a short list. Other types include `artist`, `album`, `playlist` and `video`.
2. Match title, artist and requested version (studio, live, cover). If multiple
   plausible recordings remain, offer a short choice. For an album, artist or
   playlist, use the corresponding `provider_*_list_songs` tool to get tracks.
3. For immediate playback, pass the **complete** object from `result.songs`
   or `result.videos`, including `__type__`, to `playlist_play_model_json(model)`.
   A true result means the request was accepted. Use `player_status()` to
   verify what actually started before claiming success.

## Playback and queue

- Use `player_pause()` and `player_play()` for explicit pause and resume.
  `playlist_next()` and `playlist_previous()` move through the queue.
  `player_seek(position)` takes absolute seconds. For “快进 30 秒”, add 30
  to the current position from `player_status()`. Right after starting a
  track, wait for a duration or advancing position before seeking. The
  state can already say `playing` while the track loads.
- Inspect the queue with `playlist_list_tracks()`. In ordinary playback,
  `playlist_add_model_json(model)` appends at the end without starting playback.
  Only use `playlist_clear()` for an explicit request to empty the queue.
  Keep saved provider playlists separate from the playback queue.
- Check `player_status().fm_active` before editing the queue. Appending any
  track or playing a track outside the queue exits radio mode. To change
  a curated program's upcoming songs, follow the radio guide.
