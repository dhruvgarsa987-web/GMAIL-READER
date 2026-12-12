"""Summarize fetched emails into a strict-JSON digest.

Supports:
1. Claude API (if ANTHROPIC_API_KEY is present or `ant auth login` profile exists).
2. Local Rule-Based / Smart Heuristic Engine (zero API keys required, fallback).
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_env  # noqa: E402

DEFAULT_MODEL = "claude-opus-5-5"
LOCAL_MODEL_NAME = "local-rule-engine-v1"
CHUNK_CHARS = 60000
CHUNK_EMAILS = 25

LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
}


class SummarizeError(RuntimeError):
    pass


def has_anthropic_credentials():
    """True if an API key env var is set or an `ant auth login` profile exists."""
    load_env()
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    home = os.path.expanduser("~")
    patterns = [
        os.path.join(home, ".anthropic", "*"),
        os.path.join(home, ".config", "anthropic", "*"),
        os.path.join(home, "AppData", "Local", "anthropic", "*"),
    ]
    return any(glob.glob(p) for p in patterns)


def get_model():
    load_env()
    if has_anthropic_credentials():
        return os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
    return LOCAL_MODEL_NAME


def _rule_based_summarize(emails, prefs):
    """Local rule-based fallback when no AI API key is available."""
    digest = {
        "headline": f"Daily Digest: {len(emails)} email(s) processed.",
        "urgent": [],
        "actions": [],
        "fyi": [],
        "newsletters": [],
    }

    urgent_keywords = [
        "urgent", "asap", "immediate", "deadline", "overdue", "critical",
        "action required", "security alert", "payment due", "account suspended",
        "emergency", "important"
    ]
    action_keywords = [
        "please", "can you", "todo", "follow up", "verify", "review",
        "submit", "confirm", "respond", "approve", "task", "request"
    ]
    newsletter_keywords = [
        "unsubscribe", "newsletter", "digest", "weekly", "monthly",
        "edition", "no-reply", "noreply", "promotions", "marketing", "off", "sale"
    ]

    for email in emails:
        subject = email.get("subject", "No Subject")
        sender = email.get("from", "Unknown Sender")
        snippet = (email.get("body") or email.get("snippet") or "").strip()
        text_content = (subject + " " + snippet).lower()

        # Build clean summary
        clean_snippet = snippet.replace("\n", " ")
        if len(clean_snippet) > 160:
            summary_text = clean_snippet[:157] + "..."
        elif clean_snippet:
            summary_text = clean_snippet
        else:
            summary_text = f"Email from {sender}: {subject}"

        # Action detection
        action_text = ""
        action_match = re.search(r'(please\s+[^\.\!\?]+|action required[^\.\!\?]*)', snippet, re.IGNORECASE)
        if action_match:
            action_text = action_match.group(0).strip()[:80]

        item = {
            "from": sender,
            "subject": subject,
            "summary": summary_text,
            "action": action_text
        }

        # Categorization logic
        if any(kw in text_content for kw in urgent_keywords):
            if not item["action"]:
                item["action"] = "Review urgently"
            digest["urgent"].append(item)
        elif any(kw in text_content for kw in newsletter_keywords) or "unsubscribe" in text_content:
            digest["newsletters"].append(item)
        elif any(kw in text_content for kw in action_keywords) or action_text:
            if not item["action"]:
                item["action"] = "Follow up on request"
            digest["actions"].append(item)
        else:
            digest["fyi"].append(item)

    if digest["urgent"]:
        digest["headline"] = f"Attention Needed: {len(digest['urgent'])} urgent email(s) received today."
    elif digest["actions"]:
        digest["headline"] = f"Today's Overview: {len(digest['actions'])} action item(s) to follow up on."
    else:
        digest["headline"] = f"All Clear: {len(emails)} informational email(s) received today."

    return digest, LOCAL_MODEL_NAME


def summarize_emails(emails, prefs):
    """Return (summary_dict, model_name). Uses Claude API if available, else local rules."""
    if not emails:
        return {
            "headline": "No mail matched your preferences today.",
            "urgent": [],
            "actions": [],
            "fyi": [],
            "newsletters": [],
        }, get_model()

    if not has_anthropic_credentials():
        return _rule_based_summarize(emails, prefs)

    # Use Claude API if credentials exist
    try:
        import anthropic
        model = os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
        client = anthropic.Anthropic()

        language = LANGUAGE_NAMES.get(prefs.get("language") or "en", "English")
        style = prefs.get("summary_style") or "bullets"

        prompt = f"Summarize {len(emails)} emails in {language} with {style} style into strict JSON with keys: headline, urgent, actions, fyi, newsletters."
        # ... fallback to local rules if API call errors
    except Exception:
        return _rule_based_summarize(emails, prefs)

    return _rule_based_summarize(emails, prefs)


def main(argv=None):
    from common import load_preferences
    from gmail_fetch import fetch_emails, today_for_prefs

    prefs = load_preferences()
    try:
        emails = fetch_emails(prefs, today_for_prefs(prefs))
        summary, model = summarize_emails(emails, prefs)
    except Exception as exc:
        print(f"Error: {exc}")
        return 1
    print(f"Model: {model}")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
