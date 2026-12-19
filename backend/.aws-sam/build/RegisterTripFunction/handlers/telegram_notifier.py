import json
import os

try:
    from adapters import notifier
except ImportError:
    from ..adapters import notifier


def lambda_handler(event, context):
    processed = 0
    sent = 0
    skipped = 0
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    default_chat = os.getenv("DEFAULT_TELEGRAM_CHAT_ID", "")
    for record in event.get("Records", []):
        processed += 1
        sns_message = record.get("Sns", {}).get("Message", "")
        try:
            payload = json.loads(sns_message) if isinstance(sns_message, str) else {}
        except (TypeError, json.JSONDecodeError):
            payload = {}
        chat_id = payload.get("telegram_chat_id") if isinstance(payload, dict) else None
        chat_id = chat_id or default_chat
        text = ""
        if isinstance(payload, dict):
            text = payload.get("telegram_text") or payload.get("text") or ""
            if not text:
                text = sns_message if isinstance(sns_message, str) else ""
        else:
            text = str(sns_message)
        if not bot_token or not chat_id:
            print("telegram_skipped_unconfigured")
            skipped += 1
            continue
        try:
            result = notifier.send_telegram_message(bot_token, chat_id, text)
            if result.get("ok"):
                sent += 1
            else:
                skipped += 1
        except Exception:
            skipped += 1
    return {"statusCode": 200, "processed": processed, "sent": sent, "skipped": skipped}
