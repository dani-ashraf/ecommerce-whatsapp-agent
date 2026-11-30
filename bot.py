"""Live WhatsApp bot using the neonize library.

On first run a QR code is printed in the terminal: scan it from
WhatsApp > Linked devices > Link a device. The session is then stored in
SESSION_DB, so later runs reconnect without scanning.

Each sender's phone number is used as the customer id, which gives every
customer an isolated cart and an isolated Gemini conversation (see agent.py).
"""

import logging
import os
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv
from neonize.client import NewClient
from neonize.events import ConnectedEv, MessageEv

import agent

load_dotenv()

SESSION_DB: str = os.getenv("NEONIZE_SESSION_DB", "neonize_session.sqlite3")
WORKERS: int = int(os.getenv("BOT_WORKERS", "8"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")

client = NewClient(SESSION_DB)
# Gemini calls take seconds; run them off the neonize callback thread.
executor = ThreadPoolExecutor(max_workers=WORKERS)
_seen_ids: deque = deque(maxlen=1000)  # protects against duplicate deliveries


def _extract_text(message: MessageEv) -> str:
    """Return the plain text of a message (normal or extended), or '' if it has none."""
    content = message.Message
    text = getattr(content, "conversation", "") or ""
    if not text:
        extended = getattr(content, "extendedTextMessage", None)
        text = getattr(extended, "text", "") if extended else ""
    return (text or "").strip()


def _process(message: MessageEv, phone: str, text: str) -> None:
    """Worker: ask the agent and send its single combined reply."""
    chat_jid = message.Info.MessageSource.Chat
    try:
        reply = agent.handle_message(phone, text)
    except Exception:  # noqa: BLE001 - keep the bot alive whatever happens
        log.exception("Agent failed for %s", phone)
        reply = "Sorry, something went wrong. Please try again. / حصلت مشكلة، حاول تاني من فضلك."
    client.send_message(chat_jid, reply)
    log.info("Replied to %s", phone)


@client.event(ConnectedEv)
def on_connected(_: NewClient, __: ConnectedEv) -> None:
    log.info("Connected to WhatsApp. The store agent is live.")


@client.event(MessageEv)
def on_message(_: NewClient, message: MessageEv) -> None:
    source = message.Info.MessageSource
    if getattr(source, "IsFromMe", False) or getattr(source, "IsGroup", False):
        return  # ignore our own messages and group chats
    if getattr(source.Chat, "User", "") == "status":
        return  # ignore status/broadcast updates

    message_id = getattr(message.Info, "ID", None)
    if message_id:
        if message_id in _seen_ids:
            return
        _seen_ids.append(message_id)

    phone = getattr(source.Sender, "User", "") or getattr(source.Chat, "User", "")
    text = _extract_text(message)
    if not phone:
        return
    if not text:
        client.send_message(source.Chat, "I can only read text messages for now. / أقدر أقرأ الرسائل النصية بس حالياً.")
        return

    log.info("Message from %s: %s", phone, text[:80])
    executor.submit(_process, message, phone, text)


if __name__ == "__main__":
    log.info("Starting WhatsApp bot... scan the QR code if this is the first run.")
    client.connect()  # blocks on recent neonize versions
    try:  # older neonize versions return immediately: keep the process alive
        from neonize.events import event
        event.wait()
    except ImportError:
        pass
