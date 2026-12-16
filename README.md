# SMART NUMBER INFO API

A lightweight FastAPI service for phone-number formatting and numbering-plan metadata.

## Features
- E.164, international and national formatting
- Country calling code and region code
- Country and general location description from numbering metadata
- Original carrier metadata where available
- Number type, possible/valid checks and timezone metadata
- Interactive web lookup page at `/`
- Swagger API documentation at `/docs`
- Optional API-key protection

## API

`GET /api/lookup?number=+919876543210`

Alias: `GET /api/v1/number?number=+919876543210`

Optional national-format parsing: `GET /api/lookup?number=9876543210&region=IN`

Example response fields: `international_format`, `national_format`, `e164`, `country_code`, `region_code`, `country`, `location_description`, `carrier`, `number_type`, `possible`, `valid`, `time_zones`.

## Railway deployment
- Deploy this repository as a Python service.
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Optional variable: `API_KEY`. If set, send it in the `X-API-Key` request header. If unset, endpoints are public.
- Health check path: `/health`

## Important limitations
This is a numbering-plan metadata lookup, not a telecom subscriber database. It cannot reveal the private owner's name, personal address, OTP messages, or exact/live location. Carrier and location descriptions may be unavailable or outdated, and number portability can make original-carrier metadata differ from the current carrier. Only use phone numbers you are authorized to check.
