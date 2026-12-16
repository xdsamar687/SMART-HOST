package main

import (
	"fmt"
	"log"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/sundowndev/phoneinfoga/v2/lib/number"
	tgbotapi "github.com/go-telegram-bot-api/telegram-bot-api/v5"
)

const helpText = "✦ SMART PHONE INTELLIGENCE ✦\n\nSend a phone number with country code, e.g. +919876543210\n\nCommands:\n/number +919876543210\n/help\n\nThis bot reports public numbering metadata only. It cannot identify a private owner, reveal Aadhaar records, or track live location."

func lookup(raw string) string {
	raw = strings.TrimSpace(raw)
	if !strings.HasPrefix(raw, "+") { raw = "+" + raw }
	n, err := number.NewNumber(raw)
	if err != nil { return "❌ Number format samajh nahi aaya. Country code ke saath bhejo, jaise +919876543210." }
	if !number.IsValid(raw) { return "❌ Number valid format mein nahi lag raha." }
	carrier := strings.TrimSpace(n.Carrier)
	if carrier == "" { carrier = "Provider data unavailable" }
	return fmt.Sprintf("✦ SMART PHONE INTELLIGENCE ✦\n━━━━━━━━━━━━━━━━━━━━\n📱 Number: %s\n🌍 Country: %s\n☎️ Calling code: +%d\n📞 National format: %s\n🌐 International format: +%s\n📡 Carrier metadata: %s\n🛡️ Valid: %t\n━━━━━━━━━━━━━━━━━━━━\nℹ️ Data is numbering-plan metadata, not subscriber identity or live location.", n.E164, n.Country, n.CountryCode, n.Local, n.International, carrier, n.Valid)
}

func main() {
	token := os.Getenv("BOT_TOKEN")
	if token == "" { log.Fatal("BOT_TOKEN is required") }
	bot, err := tgbotapi.NewBotAPI(token)
	if err != nil { log.Fatal("Telegram bot initialization failed") }

	go func() {
		port := os.Getenv("PORT")
		if port == "" { port = "8080" }
		http.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(http.StatusOK); _, _ = w.Write([]byte("ok")) })
		log.Printf("Health server listening on :%s", port)
		log.Fatal(http.ListenAndServe(":"+port, nil))
	}()

	u := tgbotapi.NewUpdate(0)
	u.Timeout = 30
	updates := bot.GetUpdatesChan(u)
	log.Printf("SMART Phone Intelligence bot started")
	for update := range updates {
		if update.Message == nil { continue }
		msg := update.Message
		if msg.IsCommand() {
			switch msg.Command() {
			case "start", "help":
				reply := tgbotapi.NewMessage(msg.Chat.ID, helpText)
				reply.ReplyToMessageID = msg.MessageID
				_, _ = bot.Send(reply)
			case "number":
				arg := strings.TrimSpace(msg.CommandArguments())
				if arg == "" { arg = "Please send: /number +919876543210" }
				reply := tgbotapi.NewMessage(msg.Chat.ID, lookup(arg))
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
	_ = time.Second
}
