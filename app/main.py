import os
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Header
from fastapi.responses import HTMLResponse
import phonenumbers
from phonenumbers import carrier, geocoder, timezone
from phonenumbers.phonenumberutil import NumberParseException, number_type

app = FastAPI(title="SMART NUMBER INFO API", version="1.1.0",
              description="Phone-number format and numbering-plan metadata lookup.")
API_KEY = os.getenv("API_KEY", "").strip()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = os.getenv("OWNER_ID", "9256807263").strip()
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "SMART_OPll").strip().lstrip("@")
SUPPORT_GROUP = os.getenv("SUPPORT_GROUP", "https://t.me/SMART_MUSIC_SUPPORT").strip()
CHANNEL = os.getenv("CHANNEL", "https://t.me/GIRLS_BOYS_DP_STYLISH").strip()


def protect(x_api_key: str | None):
    if API_KEY and (not x_api_key or not secrets.compare_digest(x_api_key, API_KEY)):
        raise HTTPException(status_code=401, detail="Valid X-API-Key header required")


def lookup_number(number: str, region: str | None = None):
    value = number.strip()
    if not value or len(value) > 40:
        raise HTTPException(status_code=400, detail="Enter a valid phone number.")
    try:
        parsed = phonenumbers.parse(value, region.upper() if region else None)
    except NumberParseException as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse phone number: {exc}")
    kind = number_type(parsed)
    names = {0:"FIXED_LINE",1:"MOBILE",2:"FIXED_LINE_OR_MOBILE",3:"TOLL_FREE",
             4:"PREMIUM_RATE",5:"SHARED_COST",6:"VOIP",7:"PERSONAL_NUMBER",
             8:"PAGER",9:"UAN",10:"VOICEMAIL",27:"UNKNOWN"}
    return {
        "input": value,
        "international_format": phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
        "national_format": phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL),
        "e164": phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164),
        "country_code": parsed.country_code,
        "region_code": phonenumbers.region_code_for_number(parsed),
        "country": geocoder.country_name_for_number(parsed, "en") or None,
        "location_description": geocoder.description_for_number(parsed, "en") or None,
        "carrier": carrier.name_for_number(parsed, "en") or None,
        "number_type": names.get(kind, "UNKNOWN"),
        "possible": phonenumbers.is_possible_number(parsed),
        "valid": phonenumbers.is_valid_number(parsed),
        "time_zones": list(timezone.time_zones_for_number(parsed)),
        "note": "Carrier/location are numbering-plan metadata, not live network data. No subscriber identity, private address, OTP or live location."
    }


async def start_telegram():
    if not BOT_TOKEN:
        return None
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    bot = Application.builder().token(BOT_TOKEN).build()

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("👑 OWNER", url=f"https://t.me/{OWNER_USERNAME}")],
            [InlineKeyboardButton("💬 SUPPORT GROUP", url=SUPPORT_GROUP),
             InlineKeyboardButton("📢 CHANNEL", url=CHANNEL)],
        ])
        await update.effective_message.reply_text(
            "✨ SMART NUMBER INFO BOT\\n\\n"
            "Number details ke liye:\\n/number +919876543210\\n"
            "India local number: /number 9876543210\\n\\n"
            "/help - Help\\n"
            "Note: Private identity, address, OTP ya live location nahi milti.",
            reply_markup=keyboard
        )

    async def owner_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not user or str(user.id) != OWNER_ID:
            await update.effective_message.reply_text("⛔ Owner only command.")
            return
        await update.effective_message.reply_text(
            f"👑 SMART HOST OWNER\\nID: {OWNER_ID}\\nUsername: @{OWNER_USERNAME}"
        )

    async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.effective_message.reply_text(
            "Use: /number +919876543210\n"
            "India local format: /number 9876543210\n"
            "Country, code, type, validity aur available carrier/region metadata."
        )

    async def number_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not context.args:
            await update.effective_message.reply_text("Example: /number +919876543210")
            return
        raw = " ".join(context.args).strip()
        region = None
        if len(context.args) > 1 and len(context.args[-1]) == 2 and context.args[-1].isalpha():
            region = context.args[-1].upper()
            raw = " ".join(context.args[:-1]).strip()
        elif not raw.startswith("+"):
            region = "IN"
        try:
            d = lookup_number(raw, region)
        except HTTPException as exc:
            await update.effective_message.reply_text("❌ " + str(exc.detail))
            return

        def val(x):
            return str(x) if x not in (None, "", []) else "Not available"

        msg = (
            "📱 SMART NUMBER INFO\n━━━━━━━━━━━━━━━━━━\n"
            f"Number: {val(d['international_format'])}\n"
            f"Country: {val(d['country'])}\n"
            f"Country code: +{d['country_code']}\n"
            f"Region: {val(d['region_code'])}\n"
            f"Location metadata: {val(d['location_description'])}\n"
            f"Carrier metadata: {val(d['carrier'])}\n"
            f"Type: {val(d['number_type'])}\n"
            f"Possible: {'Yes' if d['possible'] else 'No'}\n"
            f"Valid: {'Yes' if d['valid'] else 'No'}\n"
            f"Time zone: {val(', '.join(d['time_zones']))}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚠️ Carrier/location are database metadata, not live data. No private identity, address, OTP or live location."
        )
        await update.effective_message.reply_text(msg)

    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(CommandHandler("help", help_cmd))
    bot.add_handler(CommandHandler("owner", owner_cmd))
    bot.add_handler(CommandHandler("number", number_cmd))
    await bot.initialize()
    await bot.start()
    await bot.updater.start_polling(drop_pending_updates=True)
    return bot


@asynccontextmanager
async def lifespan(application: FastAPI):
    bot = await start_telegram()
    application.state.telegram_bot = bot
    try:
        yield
    finally:
        if bot:
            await bot.updater.stop()
            await bot.stop()
            await bot.shutdown()


app = FastAPI(title="SMART NUMBER INFO API", version="1.1.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def home():
    return """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>SMART NUMBER INFO</title></head><body style="font:16px system-ui;background:#0b1020;color:white;padding:30px"><h1>SMART NUMBER INFO API</h1><p>Telegram bot service and number metadata API.</p><a style="color:#9ab4ff" href="/docs">API Docs</a> · <a style="color:#9ab4ff" href="/health">Health</a></body></html>"""


@app.get("/health")
async def health():
    return {"status":"ok","service":"SMART NUMBER INFO API","version":app.version,
            "telegram_bot_configured":bool(BOT_TOKEN),
            "owner_configured":bool(OWNER_ID),
            "support_group_configured":bool(SUPPORT_GROUP),
            "channel_configured":bool(CHANNEL)}


@app.get("/api/lookup")
@app.get("/api/v1/number")
async def api_lookup(number: str = Query(..., min_length=3, max_length=40),
                     region: str | None = Query(default=None, min_length=2, max_length=2),
                     x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    protect(x_api_key)
    return {"success":True,"data":lookup_number(number, region)}
