# SMART PHONE INTELLIGENCE

Telegram phone-number metadata bot powered by the open-source PhoneInfoga number parser.

## Railway variables

Set these in Railway:

- `BOT_TOKEN`: Telegram bot token from BotFather.
- `OWNER_ID`: Owner's numeric Telegram user ID (defaults to `9256807263`).
- `PORT`: Railway provides this automatically; local default is `8080`.

Never publish your bot token.

## Telegram

- `/start` or `/help` — instructions and buttons for Support Group, Channel, and Owner.
- `/number +919876543210`
- `/id` — shows the sender's Telegram ID.
- `/owner` — owner-only identity confirmation.
- Or send a number with its country code.

## Official links

- Owner: https://t.me/SMART_OPll
- Support Group: https://t.me/SMART_MUSIC_SUPPORT
- Channel: https://t.me/GIRLS_BOYS_DP_STYLISH

## Scope and privacy

This integration uses PhoneInfoga's number parsing/validation library only. It reports numbering-plan metadata and formatting. It does not run OSINT footprint scanners, identify private subscribers, access Aadhaar or leaked databases, or provide live/exact location. Carrier information may be unavailable depending on the numbering metadata.

## Credits and license

PhoneInfoga: https://github.com/sundowndev/phoneinfoga (GPL-3.0). This project imports its number package; see upstream license and notices.
