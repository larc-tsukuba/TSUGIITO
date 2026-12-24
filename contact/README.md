# Private inbox for TSUGIITO

The Contact dialog supports https://larc-tsukuba.github.io/TSUGIITO/,
https://akikuno.github.io/TSUGIITO/ and the two
Tailscale previews. On the local preview (localhost or 127.0.0.1 on port 8702),
Contact opens the form on the HTTPS development preview. The loopback origin
never submits messages to the Worker. Allow larc-tsukuba.github.io, akikuno.github.io and
lepton-2025.tail68a763.ts.net in the shared Turnstile widget. The origin check covers the entire host,
including other Pages projects on that host. Turnstile loads at review time.
The Worker checks that the verified hostname matches the requesting origin,
and checks the action, input sizes and honeypot. The chosen topic is the
subject. The name is included in the message. The receipt ID, time, subject,
message and reply address are stored in the existing SQLite Durable Object. The browser must receive
HTTP 202 before reporting acceptance.

The daily UTC limit is 30 in total and three per IP address, with at least
60 seconds between accepted messages per address within a day. Quota keys
use a daily digest of the IP. A shared network can hit the same limit.
A backlog of 300 rejects new submissions. The free request limit can still
be exhausted. Monitor failed runs if deliveries are delayed.

## Deployment and operation

* Deploy worker.mjs using wrangler.jsonc with TURNSTILE_SECRET and a random
  256-bit INBOX_TOKEN stored in Cloudflare secrets. Set the same INBOX_TOKEN
  as a GitHub Actions secret only in the private akikuno/TSUGIITO-contact
  repository. Rotate both copies together. Never store the value in git.
* Copy deliver.yml unchanged to .github/workflows/deliver.yml on main in
  that repository. It uses only its own short-lived GitHub token with Issues
  write permission. No checkout or third-party action runs. Each job is
  limited to one minute. GitHub-hosted minutes share the account allowance.
* At minute 23 each hour the job checks repository visibility and takes
  up to ten messages. Scheduled runs can be delayed. Each bot issue has a
  hidden receipt marker. Both open and closed issues are checked on retry.
  Keep the marker until delivery has been confirmed. Confirmation removes
  the payload from Cloudflare. Only the receipt ID and timestamps remain
  until the first poll after seven days. Unconfirmed items stay queued.
  An item waiting for its confirmation ticket to be redeemed is withheld
  from the batch for at most 60 seconds.
  Messages persist in the private repository. The private delivery job does not send email. The development Worker issues a
Q-number at acceptance and requests an immediate confirmation independently of GitHub.
The same number is included in the private issue. Existing and synthetic items stay valid.

## Delivery fallback on Windows

GitHub still polls at minute 23. On the development host, Windows Task
Scheduler also runs a fixed copy of watch_delivery.py every ten minutes
while the operator is signed in. It checks only whether any item is eligible
for delivery. The same private workflow handles both triggers, serializes
runs and checks the receipt marker before creating an issue. A scheduled
GitHub run can be delayed, particularly when the PC is off.

Use a separate random 32-byte key encoded as hex for the Worker secret
READY_TOKEN. Store those ASCII bytes protected by Windows DPAPI (CurrentUser)
in ready.dpapi next to the installed script in %LOCALAPPDATA%/TSUGIITO-contact.
Never use INBOX_TOKEN for this purpose. No credentials go in the task arguments.
Use the operator's authenticated GitHub CLI and an isolated Python interpreter
with -I -B. Run the installed script with --dry-run to verify connectivity
without dispatch. Only the timestamp and outcome go to last-check.txt.
Disable the TSUGIITO contact delivery task to stop the fallback.

## Confirmation mail

Deploy `receipt.gs` in a dedicated Google Apps Script project owned by the
chosen sender. Use a versioned web app, execute as the owner, allow anonymous
POSTs, and authorize outbound HTTP and sending mail. Set the optional
Worker secret `RECEIPT_CC` to a single mailbox for copies. The Worker
omits the copy if this is already the recipient. The script does not
need permission to read the owner's Google account information.
For a code update, edit the existing deployment and select a new version
to preserve the URL. Set the resulting
HTTPS /exec URL as the development Worker secret `RECEIPT_URL`. Do not store
the URL, passwords or tokens in the repository. Removing the secret disables mail
without disabling intake.

The Worker submits a random single-use ticket after saving the inquiry. The
script redeems it within 60 seconds at the fixed inbox URL for the inquiry
number, the recipient and the optional server-configured copy address. The message is fixed text. No submitted text or name
appears in outgoing mail. The response confirms submission to the mail
service, not inbox delivery. On timeout, failed authorization or duplicate
submission the receipt still displays the saved number without promising mail.
Never retry an inquiry solely to obtain a confirmation.
* Run the workflow manually with check enabled to deliver and close one
  synthetic issue through the same queue. For a stalled backlog, check the
  action result and rerun without check. Logs contain counts and error
  types only. Never paste real messages or secrets in a workflow input.

## Offline tests

Run node --test contact/intake.test.mjs (Node 22.13 or newer) and
python -B contact/test_delivery.py and python -B contact/test_watch_delivery.py
(Python 3.11 or newer).
