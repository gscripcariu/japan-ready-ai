# Setting up Fireworks Nexus with Claude Code (beginner guide)

Nexus is the coding-agent infrastructure the **team** uses to build this repository. Every teammate does this
once, on their own computer, with **the same e-mail address they used to register for the Buildathon**.
(Commands from the official repository: https://github.com/fw-ai-external/nexus-cli — check it for updates.)

On Windows, open your **WSL Ubuntu** terminal. On macOS/Linux, open Terminal.

```bash
# 1. Install the Nexus command-line tool
curl -fsSL https://nexus.fireworks.ai/install.sh | bash

# 2. Sign in (opens a browser; use your Buildathon e-mail)
nexus login

# 3. Route Claude Code through Nexus
nexus claude

# 4. Restart Claude Code, then confirm the connection
nexus claude status
```

Then:

1. `cd japan-ready-ai` and start Claude Code. It reads `CLAUDE.md` automatically.
2. Do a first small task through it (for example ticket D0-4: "run make test and summarise the result").
3. Save evidence the same day in `nexus-evidence/<your-name>/` (see `docs/TEAM.md`).

**If something fails:** run `nexus claude status` again, restart Claude Code, and check that you logged in with
the Buildathon e-mail. Never paste your token into chat, screenshots or the repository.
