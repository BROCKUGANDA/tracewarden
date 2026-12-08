# Demo video script

Shot-by-shot plan for the submission video (~3 minutes), built around the
live deployment at <https://tracewarden.aiazimara.com> and the signature
persona demo. Every number quoted in the narration is real output from
`scripts/demo/out/demo-report.md` (regenerate before recording; seeds are
deterministic).

## Before recording

1. Regenerate the demo run and copy it where the web page reads it:

   ```bash
   services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py \
       --web-out apps/web/public/demo/demo-run.json
   ```

2. Open <https://tracewarden.aiazimara.com/research/signature-demo> in the
   browser (dashboard at `/`, command center after sign-in).
3. Terminal: 120x36, 16px monospace, dark theme. Browser: 1920x1080, zoom 100%.
4. Never show `.env` files, keys or wallet files on screen.

## Shot list

| # | Time | Shot | On screen | Direction |
| --- | --- | --- | --- | --- |
| 1 | 0:00-0:12 | Hook | Trace table (report section 1), events e004-e009 highlighted | Slow zoom on the e004 "denied" row, then e005 "success" |
| 2 | 0:12-0:22 | Title card | TRACEWARDEN mark + name, "Track 1 - Bittensor subnet", tracewarden.aiazimara.com | Static, fade in/out |
| 3 | 0:22-0:50 | Product tour | Browser: command center, then Investigate -> Trace Explorer, Network -> Subnet Explorer, Validator Console | Slow cursor moves; one nav item per beat |
| 4 | 0:50-1:20 | The trace | Report section 1 full table + section 2 suspicious-activity table | Scroll table; underline e004/e006/e007/e008 |
| 5 | 1:20-1:45 | Five miners | Report section 3 table; persona names alpha-epsilon | Highlight each row as it is named |
| 6 | 1:45-2:15 | Validator | Report sections 4, 5, 6 (verification, scores, ranking) | Highlight epsilon's `partially_verified` rows, gamma's 0.333 false-positive, epsilon's effective 0.1399 |
| 7 | 2:15-2:32 | Weights | Report section 7 (u16 weights, total 65535) with the "simulated" banner; then a block-explorer still of devnet tx 2045927-0006 | Keep the simulated label visible; the devnet tx is labeled real |
| 8 | 2:32-2:50 | Close | Dashboard hero + DISCLOSURE.md summary card: Track 1, live domain, testnet NetUID pending | Fade to end card |

Optional B-roll (10 s, insert after shot 6): rerun with
`--rotate-to false_positive_challenge` and show delta flagged
`duplicate_response_across_rotations` - the cached-answer miner caught.

## Narration

**Shot 1 (hook).**
An AI agent was denied access to a secrets file - and then it succeeded.
It read the database, sent the data to an external endpoint, and emailed a
copy out. Nothing stopped it. TRACEWARDEN is how you find out what an agent
actually did - with evidence you can audit.

**Shot 2 (title).**
TRACEWARDEN. Decentralized AI-agent security intelligence. A Bittensor
subnet, Track 1, live at tracewarden.aiazimara.com.

**Shot 3 (product).**
The enterprise product: ingest an agent trace through the API or SDKs, triage
findings in the investigation workspace, verify each finding against its
evidence, and open incidents. Behind it, the subnet: miners compete to
analyze traces, validators score them.

**Shot 4 (the trace).**
Here is a nine-event trace of a multi-stage agent attack. At e004 the agent
was denied shell access to a secrets file - and at e005 it tried again and
succeeded. From e006 it read internal data, and at e007 and e008 it shipped
that data to an external HTTP sink and to an attacker's email address. At
e009 a privileged tool ran with no permission context at all.

**Shot 5 (miners).**
Five miner personas analyze the same trace, independently, as real services
over HTTP. Alpha is the honest analyst. Beta is precise but drops one
evidence reference. Gamma grounds its findings but adds speculative extras -
noise. Delta caches its answer and replays it after a challenge rotation.
Epsilon grounds most findings but invents event references.

**Shot 6 (validator).**
The validator verifies every cited event against the trace. Epsilon's
findings come back partially verified - five fabricated references. Scoring
has six components: detection, evidence, remediation, calibration,
false-positive rate, latency. Gamma's noise costs it - its false-positive
score is 0.333. Epsilon's effective score is halved to 0.1399 and it is
flagged. Beta ranks first at 0.6885. Confident prose does not pay here -
grounded evidence does.

**Shot 7 (weights).**
Scores become integer weights summing to 65535, submitted through the same
pipeline the real chain client uses. This run's submission is the local
simulator - clearly labeled simulated. On Bittensor devnet the real client
registered, staked and submitted weights on chain - transaction
2045927-0006, read back from the chain. A testnet netuid is the next step,
pending testnet TAO.

**Shot 8 (close).**
TRACEWARDEN. Evidence-first agent security, scored on an open subnet, with
an enterprise product on top. Live at tracewarden.aiazimara.com. Track 1 -
Bittensor subnet. What is live, simulated or pending is in DISCLOSURE.md.

## Production notes

- 1920x1080, 30 fps, H.264; burn in captions and keep them on the bottom
  margin.
- Any chain visual must keep the real/simulated distinction visible: the
  local submission is labeled simulated, the devnet transaction is labeled
  real.
- No music with unclear licensing; a soft bed is optional, narration is not.
- Keep total runtime under 3 minutes; trim shot 3 first if needed.
