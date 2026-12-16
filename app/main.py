import os
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from numint.core.engine import Engine
from numint.core.parser import ParseError

API_KEY = os.getenv("API_KEY", "").strip()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "SMART_OPll").strip().lstrip("@")
SUPPORT_GROUP = os.getenv("SUPPORT_GROUP", "https://t.me/SMART_MUSIC_SUPPORT").strip()
CHANNEL = os.getenv("CHANNEL", "https://t.me/GIRLS_BOYS_DP_STYLISH").strip()

engine = Engine()


def protect(x_api_key: str | None):
    if API_KEY and (not x_api_key or not secrets.compare_digest(x_api_key, API_KEY)):
        raise HTTPException(status_code=401, detail="Valid X-API-Key header required")


async def scan_number(number: str, region: str | None = None):
    try:
        return await engine.scan(
            number,
            default_region=region.upper() if region else None,
            use_cache=True,
            with_offline=True,
            with_api=True,
            with_footprint=False,
            with_dorking=False,
            with_presence=False,
            with_sites=False,
            with_ai=False,
        )
    except ParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def report_text(profile):
    parsed = profile.input
    def val(value):
        return str(value) if value not in (None, "", []) else "Not available"

    carriers = ", ".join(dict.fromkeys(str(x.value) for x in profile.carriers if x.value))
    locations = ", ".join(dict.fromkeys(str(x.value) for x in profile.locations if x.value))
    countries = ", ".join(dict.fromkeys(str(x.value) for x in profile.countries if x.value))
    types = ", ".join(dict.fromkeys(str(x.value) for x in profile.line_types if x.value))
    validity = ", ".join(dict.fromkeys(str(x.value) for x in profile.validity if x.value))
    risk_parts = []
    for label, item in (
        ("Fraud score", profile.risk.fraud_score),
        ("Spam", profile.risk.spam),
        ("VoIP", profile.risk.voip),
        ("Recent abuse", profile.risk.recent_abuse),
    ):
        if item and item.value is not None:
            risk_parts.append(f"{label}: {item.value} ({item.source})")

    source_names = set()
    for group in (profile.carriers, profile.locations, profile.countries, profile.line_types, profile.validity):
        for item in group:
            source = getattr(item, "source", None)
            if source:
                source_names.add(str(source))
    for item in (profile.risk.fraud_score, profile.risk.spam, profile.risk.voip, profile.risk.recent_abuse):
        source = getattr(item, "source", None) if item else None
        if source:
            source_names.add(str(source))
    source_text = ", ".join(sorted(source_names)) if source_names else "Built-in numbering metadata"

    return (
        "✦ <b>SMART NUMBER INTELLIGENCE</b> ✦\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📱 <b>Number:</b> <code>{val(parsed.international)}</code>\n"
        f"☎️ <b>National format:</b> {val(parsed.national)}\\n"
        f"🌍 <b>Country:</b> {val(countries or parsed.country_name)}\n"
        f"☎️ <b>Calling code:</b> +{parsed.country_code}\n"
        f"📍 <b>Region:</b> {val(parsed.country_iso)}\n"
        f"🗺️ <b>Location metadata:</b> {val(locations or parsed.region)}\n"
        f"📡 <b>Carrier:</b> {val(carriers or parsed.carrier)}\n"
        f"📋 <b>Line type:</b> {val(types or parsed.number_type.value)}\n"
        f"❔ <b>Possible:</b> {'✅ Yes' if parsed.is_possible else '❌ No'}\n"
        f"🛡️ <b>Valid:</b> {'✅ Yes' if parsed.is_valid else '❌ No'}\n"
        f"🕒 <b>Time zone:</b> {val(', '.join(parsed.timezones))}\n"
        f"📊 <b>Provider validity:</b> {val(validity)}\n"
        f"🔍 <b>Data sources:</b> {source_text}\\n"
        + (f"\n<b>Risk signals</b>\n" + "\n".join(risk_parts) if risk_parts else "")
        + "\n━━━━━━━━━━━━━━━━━━━━\n"
        "⚠️ <i>Carrier/location are provider metadata, not live tracking. "
        "This bot does not reveal private identity, home address, OTP or live location.</i>"
    )


async def start_telegram():
    if not BOT_TOKEN:
        return None

    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
    from telegram.constants import ParseMode
    from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

    bot = Application.builder().token(BOT_TOKEN).build()
    home_keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("👑 OWNER", url=f"https://t.me/{OWNER_USERNAME}")],
        [InlineKeyboardButton("💬 SUPPORT", url=SUPPORT_GROUP),
         InlineKeyboardButton("📢 CHANNEL", url=CHANNEL)],
        [InlineKeyboardButton("🔎 CHECK NUMBER", callback_data="number_help")],
    ])

    async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.effective_message.reply_text(
            "✦ <b>SMART NUMBER INTELLIGENCE</b> ✦\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Public phone-number metadata lookup.\n\n"
            "Use:\n<code>/number +919876543210</code>\n"
            "or\n<code>/number 9876543210</code>\n\n"
            "🌍 Country • Carrier • Line type\n"
            "🛡️ Validity • Spam-risk signals • Provider results\n\n"
            "⚠️ No private identity, address, OTP or live location.",
            parse_mode=ParseMode.HTML, reply_markup=home_keyboard
        )

    async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.effective_message.reply_text(
            "📚 <b>HOW TO USE</b>\n"
            "<code>/number +919876543210</code>\n\n"
            "International format is recommended. National format defaults to India. "
            "Optional data-provider keys can be added in Railway Variables.",
            parse_mode=ParseMode.HTML, reply_markup=home_keyboard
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
        msg = await update.effective_message.reply_text("🔎 Checking public number metadata…")
        try:
            profile = await scan_number(raw, region)
            await msg.edit_text(
                report_text(profile),
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔎 CHECK ANOTHER", callback_data="number_help")],
                    [InlineKeyboardButton("🏠 HOME", callback_data="go_home")],
                    [InlineKeyboardButton("💬 SUPPORT", url=SUPPORT_GROUP)],
                ]),
            )
        except HTTPException as exc:
            await msg.edit_text("❌ " + str(exc.detail))
        except Exception:
            await msg.edit_text("❌ Lookup failed. Please try again later.")

    async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        if query.data == "number_help":
            await query.message.reply_text(
                "🔎 Send: <code>/number +919876543210</code>",
                parse_mode=ParseMode.HTML, reply_markup=home_keyboard
            )
        elif query.data == "go_home":
            await start_cmd(update, context)

    bot.add_handler(CommandHandler("start", start_cmd))
    bot.add_handler(CommandHandler("help", help_cmd))
    bot.add_handler(CommandHandler("number", number_cmd))
    bot.add_handler(CallbackQueryHandler(menu_callback))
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


app = FastAPI(title="SMART NUMBER INTELLIGENCE", version="2.0.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def home():
    return """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>SMART NUMBER INTELLIGENCE</title></head>
    <body style="font:16px system-ui;background:#0b1020;color:white;padding:30px">
    <h1>SMART NUMBER INTELLIGENCE</h1><p>Multi-provider phone-number metadata service.</p>
    <a style="color:#9ab4ff" href="/docs">API Docs</a> ·
    <a style="color:#9ab4ff" href="/health">Health</a></body></html>"""


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "SMART NUMBER INTELLIGENCE",
        "version": app.version,
        "telegram_bot_configured": bool(BOT_TOKEN),
        "api_key_protection": bool(API_KEY),
        "providers": engine.provider_infos(),
    }


@app.get("/api/lookup")
@app.get("/api/v1/number")
async def api_lookup(
    number: str = Query(..., min_length=3, max_length=40),
    region: str | None = Query(default=None, min_length=2, max_length=2),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    protect(x_api_key)
    profile = await scan_number(number, region)
    return {"success": True, "data": profile.model_dump(mode="json")}
