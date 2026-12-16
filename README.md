# SMART NUMBER INTELLIGENCE

Telegram bot + FastAPI service powered by the Numint phone-number intelligence engine.

## Features
- Multi-provider number metadata lookup (optional provider API keys)
- Built-in offline parsing and validation
- Country, region, carrier and line-type information
- Spam/fraud risk signals when a configured provider supplies them
- Provider-by-provider result attribution
- Telegram bot: /start, /help, /number
- FastAPI endpoints: /api/lookup and /api/v1/number
- Health endpoint: /health
- Optional API key protection with X-API-Key

## Railway deployment

Deploy this repository using its Dockerfile. Set these variables in Railway:

Required for Telegram:
- BOT_TOKEN = your Telegram bot token

Recommended:
- OWNER_USERNAME = SMART_OPll
- SUPPORT_GROUP = https://t.me/SMART_MUSIC_SUPPORT
- CHANNEL = https://t.me/GIRLS_BOYS_DP_STYLISH

Optional:
- API_KEY = protects lookup endpoints; clients must send X-API-Key
- NUMVERIFY_API_KEY
- VERIPHONE_API_KEY
- ABSTRACTAPI_API_KEY
- NUMLOOKUPAPI_API_KEY
- IPQS_API_KEY
- TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN (only if using the Twilio provider)

The bot works with built-in offline parsing even when no provider keys are configured. Add provider keys only in Railway Variables; never commit secrets.

## API

GET /api/lookup?number=+919876543210
GET /api/lookup?number=9876543210&region=IN

If API_KEY is set, include header:
X-API-Key: YOUR_API_KEY

## Privacy and limitations

This service reports public numbering-plan/provider metadata. It does not provide private subscriber identity, home address, OTP messages, or live location. Account-presence checks and active third-party account probing are not enabled in this Telegram/API integration. Only check numbers you are authorized to process.

## Upstream

The lookup engine is based on [Numint](https://github.com/whoamitang/numint), licensed under MIT. Its license and attribution are retained with the upstream package.
