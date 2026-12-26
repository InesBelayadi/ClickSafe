// Fictional emails for the "Try an example" buttons.
export const SAMPLES = [
  { name: "PayPal alert", sender: "PayPal Service <security@paypa1-secure.com>", reply_to: "claims@mailbox-verify.ru",
    subject: "URGENT: Your PayPal account has been limited",
    body: "Dear PayPal User,\n\nWe have detected unusual activity on your account. Your account has been limited until we verify your information.\n\nVerify immediately: http://paypal-secure-verify.xyz/confirm\n\nFailure to verify within 24 hours will result in permanent account suspension.\n\nPayPal Security Team" },
  { name: "Password expiry", sender: "IT Helpdesk <it-support@helpdesk-alert.net>", reply_to: "",
    subject: "ACTION REQUIRED: Password expires in 2 hours",
    body: "URGENT IT NOTICE\n\nYour network password will expire in 2 hours. You must reset your password immediately to keep access to your mailbox.\n\nClick here: http://192.168.44.10/login/reset\n\nIf you do not reset, your account will be locked and all pending messages will be deleted.\n\nIT Support Team" },
  { name: "Vendor portal", sender: "Atlas Vendor Support <support@atlas-vendor-portal.example>", reply_to: "",
    subject: "Please confirm your portal account",
    body: "Hello,\n\nYour portal account is ready. Please confirm your email address and password so that we can finish the setup of your account.\n\nConfirm here: http://atlas-vendor-portal.example/account/confirm\n\nThank you,\nAtlas Support" },
  { name: "Meeting notes", sender: "Lina Haddad <lina.haddad@northbridge-studio.example>", reply_to: "",
    subject: "Notes from this morning's planning meeting",
    body: "Hi all,\n\nThanks for joining this morning. Here is a short recap of what we agreed.\n\nThe design review moves to Tuesday so that Karim can present the updated wireframes. Sofia will finish the budget spreadsheet before the end of the week, and I will send the revised timeline to the client on Monday.\n\nThe next meeting is on Thursday in the small conference room. If I missed something, just reply to this message.\n\nThanks,\nLina" },
];


export const EMPTY = { sender: "", reply_to: "", subject: "", body: "" };

export const PLANS = [
  { id: "personal", name: "Personal", price: "500 DZD", per: "per month",
    points: ["50 analyses a month", "Up to 10 emails per inbox scan", "Full explanations", "Sender history and profiles"] },
  { id: "startup", name: "Startup", price: "2,400 DZD", per: "per month",
    points: ["500 analyses a month", "Up to 50 emails per inbox scan", "Everything in Personal", "Auto-scan in the background"] },
  { id: "enterprise", name: "Enterprise", price: "800K+ DZD", per: "per year",
    points: ["Unlimited analyses", "Up to 50 emails per inbox scan", "Everything in Startup"] },
];
