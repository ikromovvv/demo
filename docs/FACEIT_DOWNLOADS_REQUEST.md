# Request: Downloads API access for DemoLens

Send this through FACEIT's developer support / app dashboard contact. Fill the bracketed parts first. Do not send API keys.

---

**Subject:** Downloads API scope request for a CS2 demo-analysis app (DemoLens)

Hello FACEIT Developer team,

I am the developer of **DemoLens**, a CS2 match-analysis web app (analysis, 2D replay, coaching tips, highlights). Players sign in with
their FACEIT account and see their own matches. I would like to ask for the **Downloads API scope** (`open.faceit.com/download/v2/demos/download`)
for my server-side API key, so a player can import the demo of a match they played with one click.

**App:** [app name / app ID in the FACEIT developer portal] · **Site:** [URL once public; currently in private development]
**Contact:** [your name and email]

**What we would do with it**
- Only when the signed-in player presses "Download demo" on one of their own finished CS2 matches. No bulk or background crawling.
- Before requesting a link we check, with the Data API, that the match is `FINISHED` and that the signed-in player's FACEIT ID is on its roster.
- We fetch the signed URL immediately, stream the file once, verify it is a CS2 demo, analyse it, and keep it only for the owner. Raw demo files
  are deleted after a configurable retention period (planned default 30-60 days); the analysis statistics stay.
- We do not publish, share, resell or redistribute demo files, and we do not offer them to anyone who was not in the match.
- Per-user and global rate limits on imports (we will agree on any limit you require), caching of results so a match is never downloaded twice,
  and size limits on the files we accept.
- We never ask for FACEIT passwords or session cookies. Sign-in uses FACEIT's own OAuth flow.

**Why we need it**
Today the `demo_url` field is not downloadable without this scope, so users must download the file in a browser and upload it by hand.
The one-click import removes that friction and avoids users sending large files twice.

**Expected volume:** [for example: closed beta of 20-50 players, a few matches per player per week; will report growth before scaling].

I am happy to share a demo of the app, our privacy policy and data-deletion process, or to adjust the scope of use. Please tell me if you need
anything else (legal entity details, terms of service link, security questions).

Thank you,
[name]

---

Before sending, have ready: the privacy policy and terms pages (drafts exist at /privacy and /terms; fill the placeholders and get them reviewed), the app's public URL, and a screenshot or short video of
the import button.
