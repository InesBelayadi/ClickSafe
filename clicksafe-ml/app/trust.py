"""Sender context: well-known domains and promotional mail.

These are labels for the reader. They never change the model's score or verdict.
"""

from __future__ import annotations

import re

from .features import address_of, registered_domain

# Corporate domains only. Free mailboxes (gmail.com, outlook.com...) and bulk senders
# (sendgrid.net, amazonses.com...) are excluded: anyone can send from those.
KNOWN_DOMAINS = frozenset(
    """
google.com youtube.com microsoft.com office.com azure.com apple.com amazon.com amazon.co.uk
github.com gitlab.com bitbucket.org cloudflare.com linkedin.com twitter.com x.com facebook.com
facebookmail.com instagram.com whatsapp.com telegram.org discord.com slack.com zoom.us reddit.com
redditmail.com pinterest.com tiktok.com snapchat.com dropbox.com notion.so trello.com asana.com
monday.com airtable.com hubspot.com salesforce.com zendesk.com atlassian.com coursera.org udemy.com
edx.org khanacademy.org pluralsight.com skillshare.com udacity.com tryhackme.com hackthebox.com
portswigger.net mit.edu stanford.edu harvard.edu netflix.com spotify.com twitch.tv hulu.com
disneyplus.com primevideo.com soundcloud.com ebay.com etsy.com shopify.com paypal.com stripe.com
aliexpress.com walmart.com target.com bestbuy.com chase.com bankofamerica.com wellsfargo.com
citi.com barclays.co.uk hsbc.com lloydsbank.com medium.com nytimes.com bbc.com bbc.co.uk
theguardian.com reuters.com stackoverflow.com stackexchange.com npmjs.com pypi.org mozilla.org
anthropic.com openai.com djezzy.dz mobilis.dz ooredoo.dz algerietelecom.dz mesrs.dz skool.com
typeform.com calendly.com figma.com canva.com loom.com grammarly.com
""".split()
)

PROMO_PHRASES = [
    "unsubscribe", "opt-out", "opt out", "manage preferences", "email preferences", "mailing list",
    "newsletter", "you are receiving this", "this email was sent to", "no longer wish to receive",
    "special offer", "discount code", "promo code", "% off", "sale ends", "limited offer",
]  # fmt: skip
BULK_SENDERS = [
    "mailchimp", "sendgrid", "klaviyo", "mailgun", "constantcontact", "campaignmonitor",
    "activecampaign", "hubspot", "amazonses", "sparkpost", "postmark", "brevo", "sendinblue",
    "marketo", "pardot",
]  # fmt: skip


def is_known_domain(sender: str) -> bool:
    """True when the real address (not the display name) uses a well-known domain."""
    return registered_domain(sender) in KNOWN_DOMAINS


def is_trusted_sender(sender: str, authentication_results: str = "") -> bool:
    """Known domain AND the mail provider confirmed it with a DMARC pass.

    A From address alone is trivial to forge, so pasted emails are never trusted.
    """
    return is_known_domain(sender) and bool(
        re.search(r"\bdmarc=pass\b", authentication_results, re.IGNORECASE)
    )


def is_promotional(subject: str, body: str, sender: str) -> bool:
    """Two marketing phrases, or a bulk-mail platform in the sender's domain."""
    text = f"{subject} {body}".lower()
    host = address_of(sender).rpartition("@")[2]
    return sum(p in text for p in PROMO_PHRASES) >= 2 or any(b in host for b in BULK_SENDERS)
