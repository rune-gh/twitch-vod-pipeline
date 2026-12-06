# Design decisions

Settled product decisions and the technical findings behind them. The dated engineering log they came from is in git history (`CLAUDE.md` before the agent-text audit).

## Settled decisions

| # | Decision | Chosen |
|---|---|---|
| 1 | Transcription | **Deepgram cloud** (user has a key). Not local. |
| 2 | Video output | **Stream-copy H.264 master + auto-generated proxies** using Adobe's proxy naming convention. |
| 3 | Early cut | **Non-destructive snapshot** — recording continues untouched. |
| 4 | Control surface | **Local web dashboard** on localhost. |
| 5 | Summary style | **Editor report.** Written from the angle of an editor cutting Twitch into YouTube (long-form and Shorts): timeline, best moments, skip list, titles. Chat evidence is used for what *landed*, the transcript for what was *said*. The 2026-08-19 "objective rundown only" constraint was withdrawn for this deliverable. |
| 6 | Summary engine | **`claude -p` (Claude Code) or `grok -p` (Grok 4.6 by default).** Paid HTTP APIs (Anthropic/Kimi/DeepSeek/OpenAI) were added 2026-08-18 and removed 2026-08-19 after they failed on the ordinary case. Do not re-add a paid API; a second subscription CLI is the shape that works. `none` switches reports off. Do not pass `-m grok-build` — the CLI rejects it. The two are asked in **different shapes**: Claude is a completion over stdin, Grok is an agent handed `transcript.md` that writes `report.md`. Do not unify the argvs — see the 2026-09-02 note. |
| 7 | Channels | **Arbitrary, added at runtime. Do not hardcode any channel.** The tool is not written for a particular streamer, and no channel name belongs in the source. |
| 8 | Storage | Masters → Desktop, kept until manually cleared. Proxies → auto-deleted after 1 day. All adjustable. |
| 9 | Language | Python for new code. A retired C#/.NET predecessor exists but is not published. |
| 10 | Automatic editing | **None.** Built 2026-08-17 and retracted the same day: it worked, and it was still the wrong deliverable — an automatic cut has to be checked, and checking it means watching it. This repository records and transcribes. |
| 11 | Filler removal | **Manual, from a verbatim transcript.** Adobe's `filler` tag is not emitted (Premiere ignored it), and nothing here removes fillers from the media. `transcription.filler_words` stays on so every one is in the transcript and easy to find. |

---

## Target environment

The pipeline is developed and proven on **Windows 11** with **Python 3.14**, and the
packaging (`VODPipeline.exe`, Start Menu registration, the Chromium app window) is
Windows-specific. The Python core is portable, and since 1.1.0 the seams that were not
take a platform branch: `server._reveal_command` (Explorer / Finder / `xdg-open`),
`app.find_app_browser` (always the system browser on macOS, because Chrome there
outlives its last window and "window closed" cannot be the shutdown signal),
`util._POSIX_HINTS` (Homebrew, MacPorts, `~/.local/bin`, `~/.grok/bin`),
`h264_videotoolbox` in the proxy encoder probe, and `config.DATA_ROOT` (a pip install
keeps `config.json`/`.work`/`logs` in the per-user data directory, a clone beside the
code, `VODPIPE_HOME` overrides both). CI runs the full suite on macOS and Ubuntu as well
as Windows; `tests/test_cross_platform.py` covers the branches. No real recording has
been made on macOS.

Required on `PATH` (or set explicitly under `tools.*` in `config.json`):

- **`streamlink` 8.4+** — capture and VOD download. Older versions differ in
  `--http-proxy` coverage and still expose `--twitch-disable-ads`, which shaped
  decisions recorded below.
- **`ffmpeg` / `ffprobe`** — segmenting, remux, proxies, audio slicing, verification.
- **`python` 3.14** — no third-party packages, so no wheel-availability problem on a
  Python this new. Keep it that way.
- Optional: **`claude`** (Claude Code) and/or **`grok`** (Grok Build) for editor reports.

Hardware notes that shaped the design rather than requirements:

- **ASR is cloud partly because the reference machine has no CUDA.** On an AMD GPU a
  local Whisper cannot reach the throughput rolling transcription needs, and Deepgram
  returns word-level timings anyway, which deletes the forced-alignment stage entirely.
- **Proxies prefer a hardware encoder** (`h264_amf` on AMD) behind a runtime probe, with
  a `libx264` fallback, so a machine without one still works — just slower.
- **Assume a single drive.** Masters at ~7 GB/hr for 1080p60 fill a disk quickly; the
  free-space floor and the reservation logic below exist because of that.

---

## Technical findings that shaped the design

**streamlink 8.4.0 removed `--twitch-disable-ads`.** The Twitch plugin now exposes only
`--twitch-low-latency`, `--twitch-supported-codecs`, `--twitch-api-header`,
`--twitch-access-token-param`, `--twitch-force-client-integrity`, and
`--twitch-purge-client-integrity`. Ad avoidance has one first-class mechanism:

1. **Twitch Turbo + OAuth token**, passed as `--twitch-api-header=Authorization=OAuth <token>`.
   Turbo covers every channel, which matters because the channel list is arbitrary.

**CORRECTED 2026-08-13 — do not restore the second part.** This brief originally called
for "ad-range detection on our own recording": log the ranges, cut them from the master,
exclude them from the transcript. That was implemented and then **removed**, because
reading the installed streamlink 8.4 source shows the premise is false:

- `TwitchHLSStreamWriter.should_filter_segment()` returns `segment.ad`, so the plugin
  **drops ad segments before they are written to our stdout pipe**. Ad content is not in
  the recording, and no interval of our file corresponds to an ad. Every range cut out
  therefore removed legitimate content.
- `log.info("Will skip ad segments")` runs unconditionally in `TwitchHLSStreamReader.__init__`,
  i.e. at startup for every stream. Matching it opened a phantom ad range at t≈0 of every
  recording.
- `"Detected advertisement break of N seconds"` describes segments streamlink already
  filtered. It is wall-clock information about Twitch, not a span of our media.

Ad log lines are now stored as operational metadata only and drive nothing.
`tests/test_ads.py` locks this in. Turbo remains the mechanism; the non-destructive-master
decision is unchanged. If ad exclusion is ever revisited it must identify ads from the
recorded packets themselves.

**Deepgram returns native word-level timings.** That removes the entire forced-alignment
stage. Combined with dropping beam-5 decoding, this is the whole reason the new pipeline
is fast — the old tool's slowness was structural, not a tuning problem.

**Premiere text-based editing requires Static Transcript JSON with per-word timings, not SRT.**
An imported SRT gives captions but does not enable text-based editing. Import path:
load source in Source Monitor → `Window > Text` → **Transcript** tab → `...` menu →
`Import > Import Static Transcript`.

**Premiere censors from a word list you supply**, not from anything inside the transcript
file. The list is a separate output.

**Filler-word detection was data, not analysis — and Premiere ignored the data anyway.**
Premiere does not scan a transcript for "uh"; it reads the `filler` tag on each word, and
Adobe's note that "if you've previously transcribed a clip you'll need to re-transcribe to
add filler words to it" says the tags are attached when the transcript is made. Ours were
attached at export time, so `republish` could add them without touching Deepgram. It made
no difference: Premiere found none of them. The feature is gone; see the
`tags` note above before considering it again.

---

## Lessons from the retired predecessor

A C#/.NET 8 predecessor did the same job locally, with Whisper large-v3-turbo over Vulkan
plus Wav2Vec2 CTC alignment over DirectML. It is not published, and nothing here depends
on it; what mattered is why it was replaced.

**Carried forward:**
- The `premiere.json` Static Transcript exporter — the schema, and the rule that starts a
  new speech segment at every pause longer than 0.4s so pauses stay visible to text-based
  editing.
- The censor-word output. It is fed from a curated master word list you supply
  (`paths.censor_master_list`) rather than regenerating one per recording.

**Deliberately dropped:**
- Beam-5 Whisper decoding.
- The Wav2Vec2 CTC forced-alignment stage.
- The retry/escalation ladder built around them.

These three are exactly what made it too slow, and cloud word timings make all of them moot.

---

## Gotchas to design around

- **Free-space floor.** Refuse to open a new chunk below a configurable threshold
  (default 50 GB). One drive, no second disk.
- **A disk reservation must be one the drive can actually meet.** *CORRECTED 2026-08-16.*
  `estimate_proxy_peak_bytes` bounded the video at every output frame's *uncompressed*
  yuv420p size — a true upper bound, and a useless one: 319 GB for a 2-hour 540p60 proxy
  that really came to 538 MB, so every proxy on an 8-hour recording was refused on a drive
  with 200 GB free. It now models what H.264 emits (a bits-per-pixel ceiling anchored at
  0.15 bpp for CRF 24 and doubling every 6 steps toward lossless, capped at raw), doubled
  for headroom. That is ~8 GB for the same chunk, still 7× the real output. Under-reserving
  is the recoverable direction — `make_proxy` stages a `.partial.mp4` and cleans it up, so
  a full drive costs one failed encode, whereas over-reserving costs every proxy.
- **Chunk boundaries must land on keyframes**, and words straddling a boundary need
  handling so the transcript doesn't lose or duplicate them.
- **Transcribe rolling, not after.** Outputs should land ~1 minute after a chunk closes,
  not 6+. Snapshots should come back in seconds.
- **The pipeline is file-based** — it writes files Premiere imports. It does not need the
  Premiere or After Effects MCP servers, both of which are currently disabled.
- **`claude -p` shares your Claude subscription usage limits.** A heavy recording day can
  bump into them. Buying a way around that was tried and withdrawn (see the engine note
  above); a rundown lost to a limit is re-queued from the dashboard once it resets, and
  the transcript it is built from was never at risk.
- Twitch stream codec is usually H.264 but can vary by channel and broadcast; don't assume
  a stream-copy always yields H.264.
