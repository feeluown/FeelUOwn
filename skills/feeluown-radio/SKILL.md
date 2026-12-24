---
name: feeluown-radio
description: Curate, start, adjust, or end a finite radio program in FeelUOwn using its MCP tools. Use for requests such as “给我开个电台”, “接着播”, “按刚才第二首的感觉调台”, “结束电台”, or questions about the current program and its listening history.
---

# FeelUOwn radio

Use the connected FeelUOwn server's `radio_get_state` and `radio_apply` tools.
If the user only wants recommendations, suggest tracks in chat without changing
playback. If the tools are unavailable, explain that playback needs a connection
to the player's MCP server.

## Read before changing playback

Call `radio_get_state()` for the current song, program status, intent, upcoming
tracks, recent events and `state_version`. Pass that exact value as
`expected_version`. A new conversation can continue an active program this way.

- For “the second song I heard”, look for a `played` event with `number` 2.
  The song already playing at the start is excluded. Only the last 50 events
  are retained. Ask for a clue if the relevant event is missing.
- Respect explicit removals. A skip or playback failure alone does not establish
  a dislike. Use only context relevant to the request. Keep private chat details
  out of the user-visible title, intent and reasons.

## Submit one ordered program

Choose 1–20 tracks. Give each a title and `artists_name` or the complete song
JSON from `provider_search` in `model`. Never invent provider identifiers.
Keep version qualifiers such as Live and give a short musical reason for each
transition. Match the user's language.

Use `start` to switch to radio. The current song continues and the program
replaces the upcoming queue. FeelUOwn does not save the previous queue.
After reading the version, substitute it for the placeholder in this example
and call `radio_apply`.

```json
{
  "action": "start",
  "expected_version": "<state_version>",
  "title": "末班车前",
  "intent": "从热闹的街道慢慢过渡到安静的夜车",
  "tracks": [
    {"title": "梦中人", "artists_name": "王菲", "reason": "先接住街上的鼓点。"},
    {"title": "暧昧", "artists_name": "王菲", "reason": "放慢节奏，让人声靠近。"}
  ]
}
```

- Use `steer` only for an active program. Send the entire desired upcoming
  sequence, including tracks to keep. Omit title or intent to preserve it.
- Use `stop` with the version and no tracks to end playback and discard the
  remaining program tracks.
- On `CONFLICT`, read again and reconsider the user's latest action. Never
  replay a stale write automatically. On `SESSION_INACTIVE`, leave the new
  queue alone. Avoid using playlist tools to bypass these checks.
- Report the ordered `matched`, `unmatched` and `duplicate` results briefly.
  `NO_MATCHES` leaves playback unchanged. Matching does not guarantee access
  to the media. The program stops after its last track.
