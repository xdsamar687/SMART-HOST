import os
import secrets
import asyncio
import json
import urllib.request
import urllib.error
from urllib.parse import quote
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
NUMBER_LOOKUP_API_KEY = os.getenv("NUMBER_LOOKUP_API_KEY", "").strip()


def protect(x_api_key: str | None):
    if API_KEY and (not x_api_key or not secrets.compare_digest(x_api_key, API_KEY)):
        raise HTTPException(status_code=401, detail="Valid X-API-Key header required")


def lookup_public_caller_name(e164: str):
    if not NUMBER_LOOKUP_API_KEY:
        return None
    url = "https://numbers.online/api/v1/lookup/" + quote(e164, safe="")
    req = urllib.request.Request(url, headers={"X-API-Key": NUMBER_LOOKUP_API_KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        data = payload.get("data", payload) if isinstance(payload, dict) else {}
        name = data.get("cnam") if isinstance(data, dict) else None
        if isinstance(name, dict):
            name = name.get("name") or name.get("display_name") or name.get("value")
        return str(name).strip()[:120] if name else None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None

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
        "area_region": geocoder.description_for_number(parsed, "en") or None,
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
    from telegram.constants import ParseMode
    from telegram import BotCommand

    bot = Application.builder().token(BOT_TOKEN).build()
    HOME_KEYBOARD = InlineKeyboardMarkup([
        [InlineKeyboardButton("👑 OWNER", url=f"https://t.me/{OWNER_USERNAME}")],
        [InlineKeyboardButton("💬 SUPPORT GROUP", url=SUPPORT_GROUP),
         InlineKeyboardButton("📢 OFFICIAL CHANNEL", url=CHANNEL)],
        [InlineKeyboardButton("🔎 CHECK NUMBER", callback_data="number_help"),
         InlineKeyboardButton("📚 HOW TO USE", callback_data="how_to_use")],
    ])

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        caption = (
            "✦ <b>SMART NUMBER INFO</b> ✦\n"
            "<i>Fast • Simple • Public</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "👋 <b>Welcome!</b>\n"
            "Numbering-plan details check karne ke liye bot ka use karein.\n\n"
            "⚡ <b>QUICK START</b>\n"
            "<code>/number +919876543210</code>\n"
            "<code>/number 9876543210</code>\n\n"
            "🌐 Country • Code • Region • Carrier metadata\n"
            "📱 Number type • Validity • Time zone\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🛡️ <b>Privacy:</b> Subscriber identity, private address, OTP ya live location provide nahi hoti."
        )
        await update.effective_message.reply_text(
            caption, parse_mode=ParseMode.HTML, reply_markup=HOME_KEYBOARD
        )

    async def owner_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not user or str(user.id) != OWNER_ID:
            await update.effective_message.reply_text("⛔ Owner only command.")
            return
        await update.effective_message.reply_text(
            f"👑 SMART HOST OWNER\nID: {OWNER_ID}\nUsername: @{OWNER_USERNAME}"
        )

    async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.effective_message.reply_text(
            "📚 <b>SMART NUMBER INFO — HELP</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🔎 <b>International:</b> <code>/number +919876543210</code>\n"
            "🇮🇳 <b>India:</b> <code>/number 9876543210</code>\n\n"
            "Results may include country, calling code, region, numbering-plan carrier metadata, number type, validity and time zones.\n\n"
            "⚠️ Carrier/location are database estimates, not live network data. Private identity, address, OTP or live location are not available.",
            parse_mode="HTML", reply_markup=HOME_KEYBOARD
        )

    async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        if query.data == "number_help":
            await query.message.reply_text(
                "🔎 <b>NUMBER LOOKUP</b>\nSend a command like:\n<code>/number +919876543210</code>",
                parse_mode="HTML", reply_markup=HOME_KEYBOARD
            )
        elif query.data == "how_to_use":
            await help_cmd(update, context)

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

        caller_name = await asyncio.to_thread(lookup_public_caller_name, d["e164"])

        def val(x):
            return str(x) if x not in (None, "", []) else "Not available"

        msg = (
            "✦ <b>NUMBER REPORT</b> ✦\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📱 <b>Number:</b> <code>{val(d['international_format'])}</code>\n"
            f"👤 <b>Public caller name:</b> {val(caller_name)}\\n"
            f"🌍 <b>Country:</b> {val(d['country'])}\n"
            f"☎️ <b>Calling code:</b> +{d['country_code']}\n"
            f"📍 <b>Region:</b> {val(d['region_code'])}\n"
            f"🗺️ <b>Area / Region:</b> {val(d['area_region'])}\n"
            f"📡 <b>Carrier metadata:</b> {val(d['carrier'])}\n"
            f"📋 <b>Type:</b> {val(d['number_type'])}\n"
            f"❔ <b>Possible:</b> {'✅ Yes' if d['possible'] else '❌ No'}\n"
            f"🛡️ <b>Valid:</b> {'✅ Yes' if d['valid'] else '❌ No'}\n"
            f"🕒 <b>Time zone:</b> {val(', '.join(d['time_zones']))}\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <i>Carrier/location are database metadata, not live data. No private identity, address, OTP or live location.</i>"
        )
        await update.effective_message.reply_text(
            msg, parse_mode="HTML", reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔎 CHECK ANOTHER", callback_data="number_help")],
                [InlineKeyboardButton("🏠 HOME", callback_data="go_home")],
                [InlineKeyboardButton("💬 SUPPORT", url=SUPPORT_GROUP)]
            ])
        )

    async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        if query.data == "go_home":
            await query.message.reply_text(
                "✦ <b>SMART NUMBER INFO</b> ✦\nWelcome back! Choose an option below.",
                parse_mode="HTML", reply_markup=HOME_KEYBOARD
            )
        elif query.data == "number_help":
            await query.message.reply_text(
                "🔎 <b>Send:</b> <code>/number +919876543210</code>",
                parse_mode="HTML", reply_markup=HOME_KEYBOARD
            )
        elif query.data == "how_to_use":
            await help_cmd(update, context)

    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(CommandHandler("help", help_cmd))
    bot.add_handler(CommandHandler("owner", owner_cmd))
    from telegram.ext import CallbackQueryHandler
    bot.add_handler(CallbackQueryHandler(menu_callback))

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
