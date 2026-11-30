"""Interactive terminal simulator: test the agent and its tools without a phone.

Usage:
    python chat_simulate.py                      # chat as the default test customer
    python chat_simulate.py --phone 201012345678 # chat as a specific customer
    python chat_simulate.py --quiet              # hide the tool-call log

In-chat commands:
    /phone <number>   switch to another customer (tests session isolation)
    /reset            forget this customer's conversation memory
    /exit             quit
"""

import argparse
import logging
import sys

import agent

DIM, RESET = "\033[2m", "\033[0m"


class _ToolFormatter(logging.Formatter):
    """Print tool calls in a dim colour so they stand out from the chat."""

    def format(self, record: logging.LogRecord) -> str:
        return f"{DIM}  [tool] {record.getMessage()}{RESET}"


def _setup_logging(show_tools: bool) -> None:
    """Show tool calls (unless --quiet) and keep other loggers at warning level."""
    logging.basicConfig(level=logging.WARNING)
    tool_logger = logging.getLogger("agent.tools")
    tool_logger.propagate = False
    if show_tools:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_ToolFormatter())
        tool_logger.addHandler(handler)
        tool_logger.setLevel(logging.INFO)


def main() -> None:
    parser = argparse.ArgumentParser(description="Terminal simulator for the WhatsApp store agent")
    parser.add_argument("--phone", default="201000000001", help="customer phone number / WhatsApp ID")
    parser.add_argument("--quiet", action="store_true", help="do not print tool calls")
    args = parser.parse_args()

    _setup_logging(show_tools=not args.quiet)
    phone = args.phone
    print(f"Simulator ready. Chatting as {phone}. Commands: /phone <n>, /reset, /exit\n")

    while True:
        try:
            text = input(f"[{phone}] You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            return
        if not text:
            continue
        if text == "/exit":
            return
        if text == "/reset":
            agent.reset_session(phone)
            print("(conversation memory cleared)\n")
            continue
        if text.startswith("/phone"):
            parts = text.split(maxsplit=1)
            if len(parts) == 2 and parts[1].strip():
                phone = parts[1].strip()
                print(f"(now chatting as {phone})\n")
            else:
                print("Usage: /phone <number>\n")
            continue

        try:
            reply = agent.handle_message(phone, text)
        except RuntimeError as exc:  # e.g. missing API key
            print(f"Configuration error: {exc}")
            return
        print(f"\nAgent: {reply}\n")


if __name__ == "__main__":
    main()
