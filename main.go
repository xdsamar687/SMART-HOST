package main

import (
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"

	tgbotapi "github.com/go-telegram-bot-api/telegram-bot-api/v5"
	"github.com/nyaruka/phonenumbers"
	"github.com/sundowndev/phoneinfoga/v2/lib/number"
)

const (
	defaultOwnerID = int64(9256807263)
	ownerUsername  = "SMART_OPll"
	supportURL     = "https://t.me/SMART_MUSIC_SUPPORT"
	channelURL     = "https://t.me/GIRLS_BOYS_DP_STYLISH"
	ownerURL       = "https://t.me/SMART_OPll"
)

const helpText = "✦ SMART PHONE INTELLIGENCE ✦\n\nSend a phone number with country code, e.g. +919876543210\n\nCommands:\n/number +919876543210 - Public numbering details\n/verify - Verify your own number by sharing your Telegram contact\n/id - Show your Telegram ID\n/help\n\nVerification only confirms a contact you voluntarily share from your own Telegram account. Number reports contain public numbering metadata, not private subscriber identity or live location."

func contactRequestKeyboard() tgbotapi.ReplyKeyboardMarkup {
	button := tgbotapi.KeyboardButton{Text: "📱 Share my own phone number", RequestContact: true}
	return tgbotapi.NewReplyKeyboard(tgbotapi.NewKeyboardButtonRow(button))
}

func startKeyboard() tgbotapi.InlineKeyboardMarkup {
	return tgbotapi.NewInlineKeyboardMarkup(
		tgbotapi.NewInlineKeyboardRow(
			tgbotapi.NewInlineKeyboardButtonURL("💬 Support Group", supportURL),
			tgbotapi.NewInlineKeyboardButtonURL("📢 Channel", channelURL),
		),
		tgbotapi.NewInlineKeyboardRow(
			tgbotapi.NewInlineKeyboardButtonURL("👑 Owner", ownerURL),
		),
	)
}

func configuredOwnerID() int64 {
	raw := strings.TrimSpace(os.Getenv("OWNER_ID"))
	if raw == "" {
		return defaultOwnerID
	}
	id, err := strconv.ParseInt(raw, 10, 64)
	if err != nil || id <= 0 {
		log.Printf("OWNER_ID is invalid; using configured default")
		return defaultOwnerID
	}
	return id
}

func lookup(raw string) string {
	raw = strings.TrimSpace(raw)
	if !strings.HasPrefix(raw, "+") {
		raw = "+" + raw
	}
	n, err := number.NewNumber(raw)
	if err != nil {
		return "❌ Number format samajh nahi aaya. Country code ke saath bhejo, jaise +919876543210."
	}
	if !number.IsValid(raw) {
		return "❌ Number valid format mein nahi lag raha."
	}

	// Use offline libphonenumber metadata for broad prefix-based details.
	// These are numbering-plan estimates, not subscriber or live-network data.
	parsed, parseErr := phonenumbers.Parse(raw, phonenumbers.UNKNOWN_REGION)
	lineType := "Unavailable"
	region := "Unavailable"
	carrier := strings.TrimSpace(n.Carrier)
	if carrier == "" {
		carrier = "Unavailable"
	}
	timeZones := "Unavailable"
	if parseErr == nil {
		switch phonenumbers.GetNumberType(parsed) {
		case phonenumbers.FIXED_LINE:
			lineType = "Fixed line"
		case phonenumbers.MOBILE:
			lineType = "Mobile"
		case phonenumbers.FIXED_LINE_OR_MOBILE:
			lineType = "Fixed line or mobile"
		case phonenumbers.TOLL_FREE:
			lineType = "Toll-free"
		case phonenumbers.PREMIUM_RATE:
			lineType = "Premium rate"
		case phonenumbers.SHARED_COST:
			lineType = "Shared cost"
		case phonenumbers.VOIP:
			lineType = "VoIP"
		case phonenumbers.PERSONAL_NUMBER:
			lineType = "Personal number"
		case phonenumbers.PAGER:
			lineType = "Pager"
		case phonenumbers.UAN:
			lineType = "Universal access number"
		case phonenumbers.VOICEMAIL:
			lineType = "Voicemail"
		default:
			lineType = "Unknown"
		}
		if value, err := phonenumbers.GetGeocodingForNumber(parsed, "en"); err == nil && strings.TrimSpace(value) != "" {
			region = value
		}
		if value, err := phonenumbers.GetCarrierForNumber(parsed, "en"); err == nil && strings.TrimSpace(value) != "" {
			carrier = value + " (prefix metadata; may be outdated)"
		}
		if values, err := phonenumbers.GetTimezonesForNumber(parsed); err == nil && len(values) > 0 {
			timeZones = strings.Join(values, ", ")
		}
	}

	// Keep standard grouping, but omit India's national trunk prefix.
	national := n.Local
	if n.CountryCode == 91 {
		national = strings.TrimPrefix(national, "0")
	}

	possible := true
	if parseErr == nil {
		possible = phonenumbers.IsPossibleNumber(parsed)
	}
	return fmt.Sprintf("✦ SMART PHONE INTELLIGENCE ✦\n━━━━━━━━━━━━━━━━━━━━\n📱 Number: %s\n🌍 Country: %s\n☎️ Calling code: +%d\n📞 National format: %s\n🌐 International format: +%s\n📍 Prefix region: %s\n📡 Carrier metadata: %s\n📋 Line type: %s\n❔ Possible: %t\n🛡️ Valid: %t\n🕒 Time zone metadata: %s\n━━━━━━━━━━━━━━━━━━━━\nℹ️ Region, carrier and time zone are offline numbering-prefix estimates. They may be unavailable or outdated and do not show the subscriber’s current location or identity.", n.E164, n.Country, n.CountryCode, national, n.International, region, carrier, lineType, possible, n.Valid, timeZones)
}

func main() {
	token := os.Getenv("BOT_TOKEN")
	if token == "" {
		log.Fatal("BOT_TOKEN is required")
	}
	ownerID := configuredOwnerID()
	bot, err := tgbotapi.NewBotAPI(token)
	if err != nil {
		log.Fatal("Telegram bot initialization failed")
	}

	go func() {
		port := os.Getenv("PORT")
		if port == "" {
			port = "8080"
		}
		http.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte("ok"))
		})
		log.Printf("Health server listening on :%s", port)
		log.Fatal(http.ListenAndServe(":"+port, nil))
	}()

	u := tgbotapi.NewUpdate(0)
	u.Timeout = 30
	updates := bot.GetUpdatesChan(u)
	log.Printf("SMART Phone Intelligence bot started")
	for update := range updates {
		if update.Message == nil {
			continue
		}
		msg := update.Message

		if msg.Contact != nil {
			if msg.Chat.Type != "private" {
				_, _ = bot.Send(tgbotapi.NewMessage(msg.Chat.ID, "🔒 Please share contacts only in a private chat with this bot."))
				continue
			}
			if msg.Contact.UserID == 0 || msg.Contact.UserID != msg.From.ID {
				_, _ = bot.Send(tgbotapi.NewMessage(msg.Chat.ID, "❌ Please share your own contact using the button. Other people’s contacts cannot be verified."))
				continue
			}
			phone := strings.TrimSpace(msg.Contact.PhoneNumber)
			if phone == "" {
				_, _ = bot.Send(tgbotapi.NewMessage(msg.Chat.ID, "❌ Telegram did not provide a phone number. Please try again."))
				continue
			}
			reply := tgbotapi.NewMessage(msg.Chat.ID, "✅ Telegram contact ownership check passed.\n📱 Shared number: "+phone+"\n\nThis confirms only that you voluntarily shared your own Telegram contact; it does not identify another person.")
			reply.ReplyMarkup = tgbotapi.NewRemoveKeyboard(true)
			_, _ = bot.Send(reply)
			continue
		}
		if msg.IsCommand() {
			switch msg.Command() {
			case "start":
				reply := tgbotapi.NewMessage(msg.Chat.ID, helpText+"\n\n👑 Owner: @"+ownerUsername)
				reply.ReplyToMessageID = msg.MessageID
				reply.ReplyMarkup = startKeyboard()
				_, _ = bot.Send(reply)
			case "help":
				reply := tgbotapi.NewMessage(msg.Chat.ID, helpText)
				reply.ReplyToMessageID = msg.MessageID
				reply.ReplyMarkup = startKeyboard()
				_, _ = bot.Send(reply)
			case "verify":
				if msg.Chat.Type != "private" {
					_, _ = bot.Send(tgbotapi.NewMessage(msg.Chat.ID, "🔒 For privacy, open this bot in a private chat and send /verify there."))
					continue
				}
				reply := tgbotapi.NewMessage(msg.Chat.ID, "To verify your own number, tap the button below and share your Telegram contact. The bot will not accept someone else’s forwarded contact.")
				reply.ReplyMarkup = contactRequestKeyboard()
				_, _ = bot.Send(reply)
			case "id":
				reply := tgbotapi.NewMessage(msg.Chat.ID, fmt.Sprintf("🆔 Your Telegram ID: %d", msg.From.ID))
				reply.ReplyToMessageID = msg.MessageID
				_, _ = bot.Send(reply)
			case "owner":
				if msg.From.ID != ownerID {
					continue
				}
				reply := tgbotapi.NewMessage(msg.Chat.ID, fmt.Sprintf("👑 Owner access confirmed\nID: %d\nUsername: @%s", ownerID, ownerUsername))
				reply.ReplyToMessageID = msg.MessageID
				reply.ReplyMarkup = startKeyboard()
				_, _ = bot.Send(reply)
			case "number":
				arg := strings.TrimSpace(msg.CommandArguments())
				if arg == "" {
					arg = "Please send: /number +919876543210"
				} else {
					arg = lookup(arg)
				}
				reply := tgbotapi.NewMessage(msg.Chat.ID, arg)
				reply.ReplyToMessageID = msg.MessageID
				_, _ = bot.Send(reply)
			}
			continue
		}
		text := strings.TrimSpace(msg.Text)
		if text != "" {
			reply := tgbotapi.NewMessage(msg.Chat.ID, lookup(text))
			reply.ReplyToMessageID = msg.MessageID
			_, _ = bot.Send(reply)
		}
	}
}
