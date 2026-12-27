# Discord Editor Bot

**Write Discord posts that look good, and fix them after they are live.**

Discord Editor Bot is a small editor for your server's announcements, rules and event posts. Write with formatting,
images and a live preview, send with one click, and reopen the post whenever something changes. It runs on your own
computer, so your bot token never goes to a third-party website.

**[Download ZIP](https://github.com/VAST-ON-GIT-OPENSOURCE/Discord-Editor-Bot/archive/refs/heads/main.zip)** ·
[Get started](#get-started) · [Connect](#connect-your-discord) · [Security](#your-login-stays-with-you) ·
[Questions](#questions)

![An open welcome post: list of posts on the left, the text in the middle, a live preview on the right](docs/editor.png)

## Why use it

- **Edit instead of reposting.** Typo in the rules? New event date? Open the post, change it, save. The message stays
  where it is, and so do its link and its image.
- **See it before your members do.** The preview updates while you type: title, color, image, lists, quotes, links.
- **No embed code.** Buttons and shortcuts for bold, italic, underline, strikethrough, spoilers, links, channel links,
  code, quotes and lists.
- **Images without detours.** Drop a picture in, paste it with Ctrl+V or pick a file, up to 10 MB.
- **All your channels in one place.** With a bot token you switch between channels and see the bot's posts in each.
- **Made for announcements.** Publish to the servers that follow your announcement channel with one checkbox.
- **Nothing extra to sign up for.** Your Discord is enough. Free, no ads, no tracking.

**Pick a channel, write, send.** Every channel the bot can post in is one click away:

![New post with the channel menu open and the preview on the right](docs/channels.png)

## Get started

1. Install [Python](https://www.python.org/downloads/) 3.9 or newer. On Windows, tick **Add python.exe to PATH** in the
   installer. Nothing else is needed.
2. [Download the ZIP](https://github.com/VAST-ON-GIT-OPENSOURCE/Discord-Editor-Bot/archive/refs/heads/main.zip) and
   unpack it.
3. Start it:
   - **Windows:** double-click `Start-Editor.bat`
   - **macOS / Linux:** run `sh start-editor.sh` in the unpacked folder

Your browser opens the tool. Keep the small window open while you use it; closing it ends the tool.

## Connect your Discord

The editor stays locked until Discord has accepted your login.

![The start page: choose bot token or webhook URL, paste it, connect](docs/login.png)

| | Webhook URL | Bot token |
|---|---|---|
| **Best for** | trying it out, a single channel | running a whole server |
| **Posts to** | the one channel the webhook belongs to | every text and announcement channel the bot can use |
| **Edits** | posts of this webhook, older ones by message link | all posts of the bot, picked from a list |

**Webhook URL, the quick way**
1. In Discord, open the channel's settings → **Integrations** → **Webhooks**.
2. Create a webhook and choose **Copy Webhook URL**.
3. Choose **Webhook URL** in the tool, paste it and connect.

**Bot token, for the whole server**
1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and create an application.
2. Open **Bot**, choose **Reset Token** and copy the token. If the bot already runs somewhere else, that program needs
   the new token too.
3. Paste it into the tool and connect. If the bot is on no server yet, you get an invite link with just the permissions
   it needs: view channels, send messages, embed links, attach files, read message history.

## Your login stays with you

- **Memory only.** The token or webhook URL is never written to disk. **Disconnect**, or closing the tool, forgets it.
- **Straight to Discord.** Your login is sent to Discord and nowhere else. There is no server in between.
- **Only on your computer.** The page is reachable at `127.0.0.1`, not from your network or the internet.
- **Open to inspection.** Plain Python and JavaScript without a single extra package. Read what it does before you run it.

Treat a token or webhook URL like a password. If one leaks, reset the token or delete the webhook in Discord.

## Questions

**Can I edit posts written by people?**
No. Discord lets bots and webhooks edit only their own messages.

**Can I edit posts my bot made with another program?**
Yes, embeds and plain text messages, as long as you connect with the same bot. In a plain message you can change the
text. Polls cannot be edited.

**Does the bot have to stay online?**
No. Your posts stay in Discord when you close the tool.

**Why do I have to log in every time?**
Because your login is never saved.

**Is this an official Discord product?**
No. It is an independent tool and not affiliated with Discord.

## For the curious

The tests run against a simulated Discord, without a login or internet: `python -m unittest discover -s editor/tests`

## License

You may download and use this tool free of charge. No other permission is granted: without prior written permission you
may not copy, modify, repack, reupload or redistribute it, or use its code in other projects. See [LICENSE](LICENSE).
