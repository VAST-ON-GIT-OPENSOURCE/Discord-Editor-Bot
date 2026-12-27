# Discord Editor Bot

Write posts for your Discord server in a small local web page, with images, formatting and a live preview, and edit
posts that are already there. It runs on your own computer and talks only to Discord.

## Start
You need [Python](https://www.python.org/downloads/) 3.9 or newer, nothing else.

- **Windows:** download this repository and double-click `Start-Editor.bat`
- **macOS / Linux:** `sh start-editor.sh`

Your browser opens the tool. Keep the window open while you use it.

## Connect
The tool asks for your login first. The editor opens once Discord has accepted it.

| | Bot token | Webhook URL |
|---|---|---|
| Posts to | every text and announcement channel of one server | the one channel the webhook belongs to |
| Edits | all posts of the bot, picked from a list | posts of the webhook; older ones by message link |

**Bot token:** [Discord Developer Portal](https://discord.com/developers/applications) → your application → **Bot** →
**Reset Token**. If the bot is on no server yet, the tool shows an invite link with the permissions it needs: view
channels, send messages, embed links, attach files, read message history.

**Webhook URL:** channel settings → **Integrations** → **Webhooks** → **Copy Webhook URL**.

Discord lets bots and webhooks edit only their own messages, so posts by people cannot be changed.

## Your login stays with you
- The token or webhook URL is kept in memory only. It is never written to disk and is sent only to Discord.
- You enter it again after each start. **Disconnect** forgets it at once.
- The page is reachable only from your own computer (`127.0.0.1`).
- Treat both like a password. If one leaks, reset the token or delete the webhook in Discord.

## Tests
`python -m unittest discover -s editor/tests`

## License
You may download and use this tool free of charge. No other permission is granted: without prior written permission you
may not copy, modify, repack, reupload or redistribute it, or use its code in other projects. See [LICENSE](LICENSE).
