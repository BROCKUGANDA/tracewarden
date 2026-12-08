# SPEC - TRACEWARDEN pitch (~75 s)

GOAL:    The viewer understands TRACEWARDEN as evidence-checked agent security
         scored on an open Bittensor subnet, and trusts it because every
         number on screen is real output.
OUTPUT:  HyperFrames, 1920 x 1080, 30 fps
TIME:    75 s x 30 fps = 2250 frames. No music bed (delivered silent; no music
         source available on this machine).
LOOK:    ground #080B12 with the 64 px grid #223149 at 28%; ink #F4F7FB;
         muted #A7B4C8; one accent cyan #37D9D0 per shot (violet #8A75FF only
         in the miner world, status colours only on real findings).
         Display Space Grotesk 700 at 44-96 px, caps tracking +2 to +8 px;
         body Inter 400 at 22-32 px; every machine fact in JetBrains Mono
         400 at 18-34 px.
         Medium: a forensic terminal - hairline #172234 rules, mono data
         rows, bracket annotations, no rounded-card soup.
         Depth only from the grid and ruled panels. No glow orbs, no
         floating particles.
OBJECTS: the 9 real trace events e001-e009 (demo-report.md §1), the six-ring
         score wheel, the shield mark (apps/web/src/app/icon.svg geometry),
         the u16 weight strip (total 65535), the devnet receipt 2045927-0006
         stamped REAL, the 5-persona ranking (0.6885 / 0.6389 / 0.6385 /
         0.5874 / 0.2797 effective 0.1399).
MOTION:  enter = expo.out (0.3-0.5 s); camera moves and floods =
         power2.inOut; exits = power3.in, 40-50% shorter; staggers 2-6
         frames for rows, 60-120 ms for words. One hero move per shot.
SHOTS:   f0000-0300 s1 hook      trace rows; e004 denied pulses, e005 succeeds,
                                 exfil stream to attacker sink; whip out.
         f0300-0660 s2 problem   log wall churns vs confident prose bubble;
                                 "[no citation]"; panes squeeze to one seam.
         f0660-1200 s3 solution  seam opens into a pipeline spine; camera pans
                                 through INGEST / ANALYZE / SCORE / ACT;
                                 shield zooms out.
         f1200-1560 s4 scoring   6-segment ring + weights; 3 probes
                                 (fabrication, overconfidence, noise);
                                 u16 strip carries right.
         f1560-1950 s5 proof     live domain typed; devnet receipt REAL;
                                 local run SIMULATED; persona table.
         f1950-2250 s6 close     mark draws, wordmark wipes, URL types,
                                 Track 1 pill, DISCLOSURE line holds 3 s.
BANNED:  floating particles, glow orbs, three cards in a row, docked logo,
         everything fading and sliding up, purple-blue mesh gradients,
         invented product UI, fake dashboard numbers, titles that drift
         after landing.
QA:      f0150 (e004/e005 escalation readable), f0450 (log wall churn),
         f0600 (seam handoff), f0900 (ANALYZE stage centred),
         f1350 (ring + probe 2), f1800 (devnet receipt REAL), f2100 (mark
         drawn), f2240 (end card held).
