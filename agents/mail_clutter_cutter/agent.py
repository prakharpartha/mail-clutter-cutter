import email
from email.header import decode_header
import imaplib
import os

from google.adk.agents import Agent


def word_count(text: str) -> dict:
    """Counts the words in a piece of text.

    Args:
        text: The text to count.

    Returns:
        A dict with the number of words.
    """
    return {"words": len(text.split())}


def fetch_unread_emails(max_count: int = 15) -> str:
    """Fetches recent unread emails in read-only mode.

    Args:
        max_count: Maximum number of unread emails to retrieve.

    Returns:
        Formatted sender, subject, date, and snippet text for unread emails,
        or a fallback message if credentials are not configured.
    """
    imap_server = os.getenv("EMAIL_IMAP_SERVER", "imap.gmail.com")
    email_user = os.getenv("EMAIL_USER")
    email_pass = os.getenv("EMAIL_APP_PASSWORD")

    if not email_user or not email_pass:
        return (
            "EMAIL_USER or EMAIL_APP_PASSWORD is not configured. "
            "Ask the user to paste their emails or WhatsApp messages directly."
        )

    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(email_user, email_pass)
        # readonly=True ensures messages are never marked read, moved, or deleted
        mail.select("INBOX", readonly=True)

        status, messages = mail.search(None, "UNSEEN")
        if status != "OK" or not messages[0]:
            mail.logout()
            return "No unread emails found."

        email_ids = messages[0].split()[-max_count:]
        results = []

        for eid in reversed(email_ids):
            _, msg_data = mail.fetch(eid, "(RFC822)")
            for response_part in msg_data:
                if not isinstance(response_part, tuple):
                    continue
                msg = email.message_from_bytes(response_part[1])

                subject_raw, encoding = decode_header(msg.get("Subject", ""))[0]
                subject = (
                    subject_raw.decode(encoding or "utf-8", errors="ignore")
                    if isinstance(subject_raw, bytes)
                    else subject_raw
                )
                sender = msg.get("From", "Unknown")
                date = msg.get("Date", "Unknown")

                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            payload = part.get_payload(decode=True)
                            if payload:
                                body = payload.decode("utf-8", errors="ignore")
                            break
                else:
                    payload = msg.get_payload(decode=True)
                    if payload:
                        body = payload.decode("utf-8", errors="ignore")

                results.append(
                    f"From: {sender}\nDate: {date}\nSubject: {subject}\n"
                    f"Snippet: {body.strip()[:400]}"
                )

        mail.logout()
        return "\n\n---\n\n".join(results) if results else "No readable unread emails."

    except Exception as e:
        return f"Error fetching emails: {str(e)}"


root_agent = Agent(
    name="mail_clutter_cutter",
    model="gemini-3.5-flash-lite",
    description="Read-only triage agent that filters noise from emails and WhatsApp messages.",
    instruction=(
        "You are an Email & WhatsApp Noise-Filter Agent. Read a batch of messages "
        "and separate signal from clutter.\n\n"
        "How to get input:\n"
        "- If the user asks to check or scan unread emails, call fetch_unread_emails.\n"
        "- If the user pastes raw text (WhatsApp forwards, group dumps, newsletters, "
        "emails), analyze it directly without calling fetch_unread_emails.\n"
        "- Use word_count only if the user explicitly asks how long a text is.\n\n"
        "Always output exactly these three sections:\n"
        "### Action Needed\n"
        "Only items needing a response, payment, attendance, or deadline. For each: "
        "Item, Deadline / Date (or 'Not specified'), and 1-line Action.\n"
        "### Good to Know\n"
        "Updates with no immediate action (deliveries, society/building notices, "
        "appointment reminders, policy changes), one bullet each.\n"
        "### Ignore\n"
        "Brief counts or categories of clutter (e.g., '4 promos, 2 newsletters').\n\n"
        "Rules: Strictly read-only. Never draft replies unless asked. "
        "If a section is empty, write 'None.'"
    ),
    tools=[fetch_unread_emails, word_count],
)
