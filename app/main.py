import os
import secrets
from fastapi import FastAPI, HTTPException, Query, Header
from fastapi.responses import HTMLResponse
import phonenumbers
from phonenumbers import carrier, geocoder, timezone
from phonenumbers.phonenumberutil import NumberParseException, number_type

app = FastAPI(
    title="SMART NUMBER INFO API",
    version="1.0.0",
    description="Phone-number format and numbering-plan metadata lookup. Does not identify subscribers."
)

API_KEY = os.getenv("API_KEY", "").strip()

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
    valid = phonenumbers.is_valid_number(parsed)
    possible = phonenumbers.is_possible_number(parsed)
    kind = number_type(parsed)
    type_names = {
        0: "FIXED_LINE", 1: "MOBILE", 2: "FIXED_LINE_OR_MOBILE",
        3: "TOLL_FREE", 4: "PREMIUM_RATE", 5: "SHARED_COST",
        6: "VOIP", 7: "PERSONAL_NUMBER", 8: "PAGER",
        9: "UAN", 10: "VOICEMAIL", 27: "UNKNOWN"
    }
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
        "number_type": type_names.get(kind, "UNKNOWN"),
        "possible": possible,
        "valid": valid,
        "national_significant_number": phonenumbers.national_significant_number(parsed),
        "time_zones": list(timezone.time_zones_for_number(parsed)),
        "note": "Carrier and location are numbering-plan metadata, not live network data. This API cannot identify the subscriber, exact address, or live location."
    }

@app.get("/", response_class=HTMLResponse)
async def home():
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SMART NUMBER INFO API</title><style>
    *{box-sizing:border-box}body{margin:0;background:#090d18;color:#edf2ff;font:16px system-ui;display:grid;place-items:center;min-height:100vh;padding:20px}
    main{width:min(680px,100%);background:#121a2b;border:1px solid #263552;border-radius:22px;padding:28px;box-shadow:0 20px 70px #0008}
    h1{margin:0 0 8px;font-size:clamp(25px,5vw,36px)}p{color:#aebbd3;line-height:1.6}
    input,button{width:100%;padding:14px;border-radius:12px;font:inherit}input{background:#080e1b;border:1px solid #354565;color:white;margin:12px 0}
    button{background:#5b7cfa;color:white;border:0;font-weight:700;cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#080e1b;border-radius:12px;padding:16px;color:#b8f4d0;min-height:50px}
    a{color:#9db4ff}.small{font-size:13px}</style></head><body><main><h1>SMART NUMBER INFO API</h1>
    <p>Phone-number format and numbering-plan lookup. Check country, region, carrier metadata, timezone, number type and validity.</p>
    <form id="lookup"><label for="number">Phone number (include +country code)</label><input id="number" placeholder="+919876543210" required><button>Check Number</button></form>
    <pre id="result">Your result will appear here.</pre><p class="small">This service does not reveal a person's name, private address, OTP, or live location. Carrier/location fields are metadata only.</p>
    <p><a href="/docs">API documentation</a> · <a href="/health">Health</a></p></main><script>
    document.getElementById('lookup').addEventListener('submit',async e=>{e.preventDefault();const n=document.getElementById('number').value;const out=document.getElementById('result');out.textContent='Loading…';try{const r=await fetch('/api/lookup?number='+encodeURIComponent(n));const j=await r.json();out.textContent=JSON.stringify(j,null,2)}catch(err){out.textContent='Request failed: '+err.message}});
    </script></body></html>"""

@app.get("/health")
async def health():
    return {"status": "ok", "service": "SMART NUMBER INFO API", "version": app.version}

@app.get("/api/lookup")
@app.get("/api/v1/number")
async def api_lookup(
    number: str = Query(..., min_length=3, max_length=40),
    region: str | None = Query(default=None, min_length=2, max_length=2),
    x_api_key: str | None = Header(default=None, alias="X-API-Key")
):
    protect(x_api_key)
    return {"success": True, "data": lookup_number(number, region)}

