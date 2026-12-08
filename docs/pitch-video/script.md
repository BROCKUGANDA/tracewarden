# Pitch video script (~95 s)

Short pitch cut for the Track 1 submission. Complements the full 3-minute
walkthrough in [`../demo-video-script.md`](../demo-video-script.md): this cut
leads with the problem and the subnet thesis, and keeps the demo's rule that
every number on screen is real output and every chain visual keeps the
real/simulated distinction visible.

- Format: 1920x1080, 30 fps, H.264. Burned-in captions, bottom margin.
- Brand: OBSIDIAN SIGNAL (`packages/design-system`). Obsidian `#080B12`
  background, signal cyan `#37D9D0`, intelligence violet `#8A75FF`.
- Testnet NetUID pending; never imply a testnet registration exists.
  The devnet transaction `2045927-0006` is real and may be labeled real.
  The weight submission shown from the local run is labeled simulated.

## Shot list

| # | Time | Shot | Asset | On screen |
| --- | --- | --- | --- | --- |
| 1 | 0:00-0:10 | Hook | `clips/clip-01-hook.mp4` over `png/backplate-glow.png` | Mono trace rows e004-e009; e004 `denied` pulses critical red, e005 flips to `success`, e007/e008 highlight exfil |
| 2 | 0:10-0:22 | Problem | `svg/diagram-problem.svg` | Noisy log wall vs. a confident prose bubble citing nothing |
| 3 | 0:22-0:40 | Solution | `svg/diagram-pipeline.svg` | Trace -> Miners -> Validator -> Dashboard, one stage lit per beat |
| 4 | 0:40-0:52 | Why a subnet | `svg/diagram-scoring.svg` | Six-component ring + u16 weight bars, total 65535 |
| 5 | 0:52-1:05 | Proof | `clips/clip-02-network.mp4`, then real screen capture | Live domain, devnet tx `2045927-0006` (labeled real), persona demo |
| 6 | 1:05-1:15 | Close | `svg/end-card.svg` (+ `clips/clip-04-close.mp4` optional tail) | Mark, tagline, Track 1, URL, DISCLOSURE line |

Opening title card (`svg/title-card.svg`) holds 1.5 s before shot 1 if the cut
needs a bumper. Backplates: `png/backplate-grid.png` for static cards,
`png/backplate-glow.png` under motion clips.

## Narration

**Shot 1 (hook).**
An AI agent was denied access to a secrets file - then tried again, and
succeeded. It read your database and shipped it out. Nothing stopped it.

**Shot 2 (problem).**
After an incident, teams get noisy logs - or an LLM that sounds confident
and cites nothing. Neither survives an audit.

**Shot 3 (solution).**
TRACEWARDEN turns an agent's execution into a trace and puts it in front of
a decentralized network of miners. Validators verify every cited event,
score six weighted components, and set chain weights. Security teams get an
auditable verdict in the dashboard.

**Shot 4 (why a subnet).**
An open market of analyzers beats any single vendor model - if scoring
can't be gamed. Fabrications lose on evidence. Overconfidence loses on
calibration. Noise loses on false-positive rate. And weights are data,
never hardcoded.

**Shot 5 (proof).**
Live today at tracewarden.aiazimara.com. Real chain client on Bittensor
devnet: registered, staked, and weights submitted on chain - transaction
2045927-0006. Five competing miner personas, scored by the real validator,
with fabrication flagged and noise penalized.

**Shot 6 (close).**
TRACEWARDEN. Evidence-first agent security, scored on an open subnet.
Track 1 - Bittensor subnet. What is live, simulated or pending is in
DISCLOSURE.md.

## Asset map

| File | Use |
| --- | --- |
| `svg/title-card.svg` | Opening bumper (1.5 s) |
| `svg/end-card.svg` | Shot 6 |
| `svg/logo-signal.svg` | Watermark, lower third |
| `svg/logo-mono-light.svg` | Overlay on photos/backplates |
| `svg/logo-mono-dark.svg` | Light contexts (docs, slides) |
| `svg/logo-lockup.svg` | Mark + wordmark, header use |
| `svg/diagram-problem.svg` | Shot 2 |
| `svg/diagram-pipeline.svg` | Shot 3 |
| `svg/diagram-scoring.svg` | Shot 4 |
| `svg/backplate-grid.svg` | Source for `png/backplate-grid.png` |
| `png/backplate-glow.png` | Under motion clips |
| `clips/clip-01-hook.mp4` | Shot 1 motion layer |
| `clips/clip-02-network.mp4` | Shot 5 intro motion |
| `clips/clip-03-scoring.mp4` | Optional B-roll for shot 4 |
| `clips/clip-04-close.mp4` | Optional closing tail |

## Rules carried from the demo script

- Regenerate the persona demo before recording
  (`scripts/demo/orchestrate.py`); numbers on screen must match
  `scripts/demo/out/demo-report.md`.
- Never show `.env` files, keys or wallet files.
- Any chain visual keeps the real/simulated distinction visible.
