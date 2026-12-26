# Telegram Caption Changer

Python polling worker. Requires Telegram bot token, numeric owner ID and Heroku Postgres DATABASE_URL. No logger. No media download. Use only with channels and media you are authorized to post.

## Heroku
Create a Heroku app with Python buildpack. Add Heroku Postgres (paid plans may apply); it sets DATABASE_URL automatically. Set BOT_TOKEN and OWNER_ID in Config Vars. Deploy this repo and scale worker to 1. Do not run multiple polling workers for the same token. app.json provides a Heroku deploy manifest for GitHub-based deployment. Check current Heroku pricing before provisioning.

## Commands (private chat)
- /id: show numeric user ID (also works before authorization)
- /auth USER_ID, /unauth USER_ID, /users: owner only
- /setchat -100... or /setchat @publicchannel: authorized user must be channel admin with posting permission; bot must be admin with posting permission.
- /setusername @username: set Downloaded By text (also accepts without @)
- /status: show settings

Send photo, video or document with caption in private chat. Bot copies it to the user's connected channel with new caption. Recognizes labeled Index, Title, Batch, Topic, Quality lines separated by :, », =, | or -. Unrecognized formats are not reliably parsed; title falls back to filename or first suitable caption line. Missing fields are omitted. Video dimensions are used if no quality field. Each file is posted separately, including albums. Text-only messages and editing existing channel posts are not supported. Telegram restrictions on protected content and caption length apply. Settings persist in Postgres. Do not share bot token. No live Telegram/Heroku integration test performed.
