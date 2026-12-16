FROM golang:1.23-alpine AS builder
RUN apk add --no-cache git
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/smart-host .

FROM alpine:3.20
RUN apk add --no-cache ca-certificates
COPY --from=builder /out/smart-host /app/smart-host
EXPOSE 8080
CMD ["/app/smart-host"]
