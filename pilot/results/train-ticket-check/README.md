# Train Ticket with 600 passengers: does it fit? 31 December 2026
**Application:** Train Ticket (`second-app/`, 28 services). **Method running:** ours after the CPU fix (`steady`, 85%), at most 4 copies per service. **Load:** Azure pattern 6, up to 600 passengers.
**This is a check, not a result.** No other autoscaler was tried.

**It fits, just barely.** In both mixes no pod restarted or was killed, and 100.0% of requests were properly answered.

| Mix of actions | Most memory in use | Least left | Services that scaled |
| --- | --- | --- | --- |
| Draft | 9.2 GB | 1.5 GB | log-in |
| More searches | 9.7 GB | 1.0 GB | log-in, basic, orders |

![Memory and copies](memory-and-copies.png)

By the rule in [docs/TRIALS.md](../../../docs/TRIALS.md) both fit, so the mix with more searches is preferred. Two warnings:
- **Little scales.** At most three services needed a second copy, and only in the last 90 seconds, so this load says little about an autoscaler. It needs smaller copies or heavier use, and there is hardly
  any memory for that on the laptop.
- **Windows itself had only 0.2-1 GB free**, so the response times aren't reliable.

Raw data: [second-app/fit](../../../second-app/fit). The test user's log-in token was removed from two files before they were committed.
