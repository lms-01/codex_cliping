# Connect an agent to Clip Studio

Start Clip Studio from a local clone with [the Windows setup instructions](../README.md#open-the-studio). Point your shell, HTTP client, or custom actions at `http://127.0.0.1:8765`. Keep the server bound to localhost. A remote agent's localhost refers to its own machine or container.

The [complete HTTP contract and PowerShell example](../plugins/clip-studio/skills/clip-studio/references/api.md) ship with the skill so they are available after installation. Agents that only need to check the connection can call `GET /api/projects`.
