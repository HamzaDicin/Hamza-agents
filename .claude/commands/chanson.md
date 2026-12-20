---
description: Write original French song lyrics in the right style and generate them on Hamza's Suno account
argument-hint: "[number of songs, default 1] [theme] [style or 'like <artist>'] [optional: voice, length, audience]"
---

Make French songs for Hamza. Arguments: $ARGUMENTS

1. Read from the arguments: the number of songs (default **1**), the theme, the style, and any voice
   (male / female / duet / choir), length or audience. If the **theme** or the **style** is missing,
   ask Hamza once, in one short message, before delegating (offer 3–4 style choices: chanson française,
   variété pop, rap FR, afro-pop, zouk, raï, R&B, slam, gospel, comptine).
2. Check credits first with `mcp__Suno_AI__account-usage`. If the songs asked need more credits than are
   left, tell Hamza and offer lyrics only for the rest.
3. Delegate to `chanson-suno` with the number, theme, style, options and today's date. Several songs →
   one agent per song, run in parallel, each with its own theme or angle and a different title.
   Include this line in every task: *"First, check the skills listed in your session and load every one
   relevant to this work with the Skill tool (Hamza adds new skills often); report which skills you used."*
   Remind it: original lyrics only, no artist names in the Suno style, ONE Suno call per song, never publish.
4. Check the result yourself: open `paroles.md`, confirm the chorus repeats identically, the style has no
   artist name, and `suno.json` has the song links.
5. Report in the agent's short format with the song links ready to tap.
