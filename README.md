# SMART PHONE INTELLIGENCE

Telegram phone-number metadata bot powered by the open-source PhoneInfoga number parser.

## Railway
Set the environment variable:
- `BOT_TOKEN`: Telegram bot token from BotFather

Railway automatically provides `PORT`. The service exposes `/health`.

## Telegram
- `/start` or `/help`
- `/number +919876543210`
- Or send a number with its country code.

## Scope and privacy
This integration uses PhoneInfoga's number parsing/validation library only. It reports numbering-plan metadata and formatting. It does not run OSINT footprint scanners, identify private subscribers, access Aadhaar or leaked databases, or provide live/exact location. Carrier information may be unavailable depending on the numbering metadata.

## Credits and license
PhoneInfoga: https://github.com/sundowndev/phoneinfoga (GPL-3.0). This project imports its number package; see upstream license and notices.
