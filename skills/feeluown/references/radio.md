# Curated radio in FeelUOwn

Use `radio_get_state` and `radio_apply` to plan a finite program that keeps
playing after the conversation closes. A provider's personal radio can be
playing while the curated program status is `idle`. Only an `active` curated
program accepts `steer` or `stop`.

## Read the program

Call `radio_get_state()` for the current song, program status, intent, upcoming
songs, recent events and `state_version`. A new conversation can continue an
active program this way. For a question about listening history, just read
the state. For a change, pass that exact version as `expected_version`.

- For “the second song I heard”, look for a `played` event with `number` 2.
  The song already playing at the start is excluded. Only the last 50 events
  are retained. Ask for a clue if the relevant event is missing.
- If the user wants to adjust a program and none is active, explain that
  starting a new program will replace the upcoming queue. Start only if
  the user wants that change.
- Use the desktop card's feedback for this program when the user next asks
  to adjust it. Favor `liked` songs, use `more_like_this` as a cue for similar
  selections and avoid `disliked` songs. Respect explicit removals. A skip or
  playback failure alone does not establish a dislike.
- Use only context relevant to the request. Keep private chat details
  out of the user-visible title, intent and reasons.

## Submit one ordered program

Send 1–10 songs in playback order in `songs` for both `start` and `steer`.
If you already have the complete song JSON from `provider_search`, put it in
`model` to avoid another search. Otherwise provide `title` and `artists_name`.
Never invent provider identifiers. Keep version qualifiers such as Live and
give a short musical reason for each transition in the user's language.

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
  "songs": [
    {"title": "梦中人", "artists_name": "王菲", "reason": "先接住街上的鼓点。"},
    {"title": "暧昧", "artists_name": "王菲", "reason": "放慢节奏，让人声靠近。"}
  ]
}
```

- Use `steer` only for an active program. Send the entire desired upcoming
  sequence, including songs to keep. To append a song, keep the existing
  `upcoming` entries in order and add the new song at the end. Preserve exact
  recordings by matching their `source` and `identifier` to complete models
  from `playlist_list_songs()`. Keep each song's reason. Omit `title` or
  `intent` to keep its current value. If the request exceeds 10 songs, offer
  a shorter selection. Splitting it across calls would replace earlier songs.
- Use `stop` with the version and omit `songs` to end playback and discard
  the remaining songs. Listening history remains readable after the end.
  Use `player_pause()` for a temporary pause.
- On `CONFLICT`, read again and reconsider the user's latest action. Never
  replay a stale write automatically. On `SESSION_INACTIVE`, leave the new
  queue alone. Avoid using playlist tools to bypass these checks.
- Report the ordered `matched`, `unmatched` and `duplicate` results briefly.
  `NO_MATCHES` leaves playback unchanged. Matching does not guarantee access
  to the media. The program stops after its last song.
