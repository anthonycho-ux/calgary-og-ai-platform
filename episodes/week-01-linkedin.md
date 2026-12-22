# Week 01 LinkedIn Flagship Draft — "Did You Order In Time?"

> **Status:** Ready for your 1-minute read & manual post. Reframed from the committee-origin lead to the v5 artifact arc: question → verified evidence → the mirror → falsifiable close. All numbers trace to Petrinex `2026-10` public data or the repo's documented lead-time constants. Absolute dates used (not day-counts) so the post stays true as time passes.
>
> **Distribution note:** pair with `ep01-linkedin-carousel/ep01-carousel.pdf` as the native document post. The interactive artifact is localhost-only — do not link it publicly until it's hosted. This text stands alone without it.

---

## LinkedIn Post Body

Did you order in time?

For spring 2027 turnarounds in central Alberta, the answer has been no since last January. The heavy steel — compression trains, sour-service vessels, severe-service valves — had to be on site before the thaw, which meant purchase orders due eleven months ago. Most windows closed quietly, in committees, without a single argument.

I mapped the problem against real data instead of slideware. Alberta's Petrinex facility registry lists 125,365 facilities; the active rotating wedge — 2,409 compressor stations and 446 gas plants — is where turnaround physics actually lives. Overlaying that wedge against Alberta seasonal weight-restriction regimes (`open.alberta.ca` records + documented township thaw proxies): 69% sits inside road-ban territory, and 121 sour-service facilities carry the harshest metallurgy penalties.

The economics were never the constraint. Using documented outage-cost assumptions and lead-time constants, our internal modeled payback on a single prevented collision runs under nine months across operator scales. Capital wasn't the bottleneck. The signature was.

Here's the part that should bother you: spring 2027 can't be saved — but spring 2028 still can. The longest-lead item in the stack, the packaged compression train, has a latest-viable PO deadline of **January 8, 2027** for a May 2028 turnaround. After that, the physics wins by default again.

Years ago in Calgary, I watched the same failure mode from the inside — a straightforward data fix stalled for weeks by three executive gatekeepers, then smoothed over with "we are all one team" theater. AI agents don't stall that way. They answer with measured data, flag missing inputs deterministically, and leave an auditable trail. But agents don't sign purchase orders either. That part is still yours.

I open-sourced the full playbook — the ingestor, the constraint engine, the P&L simulator, and the falsifiers that would prove this model wrong — on GitHub: github.com/anthonycho-ux/calgary-og-ai-platform

If you're a Calgary or Houston turnaround planner, reliability lead, or SCM director and want to stress-test this against your own fleet: send an anonymized SAP PM or Maximo material-master export (equipment IDs + lead times, no pricing needed) and I'll return a custom PO-deadline & road-ban collision audit within 48 hours.

---

## Why this structure (for your read, not for posting)

- **Question hook in line 1** — POV ownership: the reader is the subject, same discipline as the artifact.
- **Absolute dates** — "January 8, 2027" stays true; "31 days" decays into a lie by January.
- **Committee story demoted to one paragraph** — it now earns the "signature was the bottleneck" beat instead of leading with nostalgia.
- **Falsifiers live in the repo** — the post promises them, the repo carries them. Track-record building starts with predictions that can be graded.
- **Honest gap disclosed above** — no fake link to the localhost artifact.

## Visual Brief (*Ghost in the Shell: Innocence*)

[VISUAL BRIEF] Unchanged from prior draft — the one-way-glass split remains the right metaphor for this post: amber-side committee stall on the left, cyan-side verified Petrinex telemetry resolving `125,365 facilities → 2,855-asset wedge → Jan 8 PO deadline` on the right.
