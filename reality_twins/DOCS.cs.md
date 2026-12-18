# Czech This View Publisher

[Overview](README.md) · [More projects](https://github.com/Jirkas-prog)

Publish one prepared Instagram photo post at the start of each timed event in a selected Home Assistant calendar. Drag queue cards to change their order; the image and matching caption file are renamed together.

New installations are paused. Browser sign-in and Home Assistant calendars are the defaults. No calendar, import folder or Instagram account is selected automatically.

## Install on Home Assistant OS

The package declares aarch64 and amd64 architectures. Raspberry Pi 5 with 64-bit Home Assistant OS uses aarch64.

1. Open **Settings → Apps → Install app**, or **Settings → Add-ons → Add-on store** on older versions.
2. In the store menu, choose **Repositories** and add `https://github.com/Jirkas-prog/home-assistant-addons` if it is not already listed.
3. Reload the store and install **Czech This View Publisher**. The first build requires internet access to download the Python base image and dependencies.
4. Keep `queue_dir` set to `/share/reality_twins/PLANNED` and `timezone` set to `Europe/Prague`, or configure another shared queue folder and IANA time zone. A host computer's drive path is not a container path.
5. Start the app and open its web interface. Enable its sidebar entry if desired.

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Czech This View Publisher in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

If the repository already ends in `.git`, keep it and update that existing installation. The [legacy installation link](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git) opens that identity. Adding the address without `.git` creates a separate app identity; it does not migrate your data.

The name changed in 0.2.0. The repository, technical slug `reality_twins` and data directories remain unchanged; update the existing app to retain its queue, settings and history.

Management traffic uses Ingress on port 8099. The `homeassistant_api` permission allows calendar reads through the Supervisor proxy; its token stays on the server. Browser sign-in needs no public port mapping, domain or reverse proxy. Protection mode can remain enabled.

For local development, copy the entire `reality_twins` directory to the device's local apps folder, for example `/addons/reality_twins`, and reload the store. A Samba or SSH app must have access to that folder. This is separate from `/config/custom_components`.

## Supervisor options and interface language

The Home Assistant Configuration tab exposes these options; calendar, account, import and Story settings are managed inside the app.

| Option | Default | Meaning |
| --- | --- | --- |
| `queue_dir` | `/share/reality_twins/PLANNED` | Writable folder containing prepared image/caption copies. Moving this setting does not move existing files. |
| `timezone` | `Europe/Prague` | IANA time zone used when initializing app settings. Existing saved settings take precedence; review the time zone inside the app when changing an established installation. |
| `8098/tcp` | Disabled | Optional media/OAuth listener for the official API method. It does not expose the dashboard and is unnecessary for browser sign-in. |

### Interface language

Select **CS / EN** in the header. The app saves the choice in this browser’s local storage and restores it after a page reload or browser restart. The app’s sign-in view reads the same saved choice. Each browser/device has its own preference. If local storage is unavailable or cleared, the app defaults to Czech; switching remains available for the current page.

The Supervisor option labels follow Home Assistant’s language. Instagram’s external page has its own language. Changing the app language does not translate captions, filenames, account names, calendar titles or other user data. It also does not change the required language of your prepared Instagram content.

## Standalone Docker

Home Assistant Container does not include the Supervisor app store. From the repository root, build this app and run it with persistent volumes:

~~~console
docker build -t czech-this-view:local reality_twins
docker run -d --name czech-this-view --restart unless-stopped -e RT_STANDALONE=1 -p 127.0.0.1:8099:8099 -p 127.0.0.1:8098:8098 -v czech-this-view-data:/data -v czech-this-view-share:/share czech-this-view:local
docker logs --tail=100 czech-this-view
~~~

Open [http://localhost:8099](http://localhost:8099) on the Docker host. Private state is stored in the `czech-this-view-data` volume and shared files in `czech-this-view-share`. Both host ports bind to `127.0.0.1`. Use an SSH tunnel or an authenticated internal proxy for remote management. Never expose the dashboard publicly. Upload image/TXT pairs through the dashboard, or deliberately mount your prepared import directory read-only below `/media`.

The built-in Home Assistant calendar connection requires a Supervisor token supplied by Home Assistant OS. Standalone operation can use the explicit internal scheduler; it does not read a remote Home Assistant calendar automatically.

After source changes, pause publishing, back up both volumes, rebuild the image and recreate only the container with the same volume names and options. Do not remove the volumes. A plain container restart does not replace its image. Check the account, queue and schedule before resuming. Keep private state and queue files out of public repositories or release packages.

## Prepare the queue

Place copies of final JPEG/PNG posts and their caption files in PLANNED, or upload them through the dashboard. Captions are UTF-8 text. Each image needs one unambiguous matching caption: either the same stem with .txt, or the same stem followed by __caption.txt.

~~~text
0001__church__WORLD-CZECHIA.jpg
0001__church__WORLD-CZECHIA__caption.txt
0002__butterfly__AI-SLOP-REALITY.png
0002__butterfly__AI-SLOP-REALITY.txt
~~~

The app discovers files periodically and offers a manual scan. Drag cards to reorder them. It updates numeric prefixes such as 0001__ and 0002__ on both image and caption; descriptive filename parts remain. Do not rename or overwrite files concurrently in another application while reordering.

Select an image to open its full preview and complete caption. **Edit text** shows the photo alongside its editable caption. You can also use the up/down buttons to reorder on a phone or with a keyboard.

Upload each photo and its matching TXT together. A photo without a TXT can be added, but the import result identifies the missing caption; use **Edit text** to add it. A TXT uploaded later on its own is rejected, because the managed photo has already been renamed. Ambiguous pairs, unsupported dimensions and invalid text are rejected before the batch is written. Import feedback reports the number of added posts.

Keep original photographs and any other application's catalogued output folders outside the managed queue. Reordering is a real filesystem operation. Use a dedicated directory of copies, not another workflow's recorded source files.

Instagram receives a separate JPEG copy. The publishing path checks image size and aspect ratio and prepares sRGB data. It does not invent a caption or change the scene. The shared image preparation accepts ratios from 4:5 to 1.91:1, a width of at least 320 pixels and a prepared JPEG smaller than 8 MB.

## Publish an extra post now

In **Queue**, choose **Publish next now**. Review the first photo, its caption and the connected account, then confirm immediate publication. This publishes one extra post independently of the calendar. It does not remove or reschedule any calendar event, and it does not enable or pause automatic publishing. You can use it while scheduling is paused.

After confirmed publication, the post moves to history and the remaining queue is renumbered. The next scheduled event publishes the new first post. If the queue changes while the preview is open, reopen the preview before sending. Duplicate requests for the same manual action do not publish an additional post.

The account must be connected and the first post ready. If a publication is already running or a result needs review, resolve that state first. A missing confirmation or network error does not prove that nothing was published: check history and the Instagram profile before trying again.

## Automatic import folder

In **Settings → Automatic import**, choose an existing directory under `/share` or `/media`, then enable automatic import and save. The directory picker lists folders mounted in Home Assistant, including network storage mounted there. A drive such as `D:` on another computer is not directly accessible inside the app; copy prepared files to shared storage or mount that storage in Home Assistant first.

Use a dedicated source directory, for example `/share/instagram-import`. Keep it separate from PLANNED, PUBLISHED and private app data. The app checks it about every 30 seconds, even while publishing is paused. Each photo must have exactly one matching UTF-8 TXT, using the same stem or `__caption.txt`. Both files must remain unchanged across two checks at least ten seconds apart. Files still being copied wait for a later check.

Ready pairs are copied in alphabetical order and appended to the managed queue. Originals are never renamed, moved or deleted. Image hashes retained in the queue database prevent repeat imports, including after restart, source renaming and successful publication. A new caption alone does not create another post from the same image; edit the queued caption in the dashboard. Subfolders are not imported recursively. The status shows imported, pending and duplicate counts plus file-specific problems. **Scan now** checks the saved folder manually, even when automatic import is off; it still observes the settling period.

## Sign in with the app browser

1. Open **Settings → Instagram → Open Instagram sign-in**.
2. A separate browser view displays the real `instagram.com` page running inside the app. Enter credentials and complete any supported Instagram verification there.
3. Choose **Finish and verify**. Confirm that the displayed account is the intended one, then enable publishing when the queue and calendar are ready.

The app browser and your computer's ordinary browser have separate sessions. Simply signing in in another tab does not connect this app. The app-owned Chromium profile stays in private `/data/instagram-browser` and is reused after restart. Password saving is disabled; authenticated sessions remain sensitive private data. No cookies or browser debugging port are exposed by the dashboard, and the browser does not receive Home Assistant's Supervisor token.

Opening sign-in pauses publishing. The interactive view expires after fifteen minutes without input; finish or close it before resuming the scheduler. The same browser session opens Instagram's post editor, preserves the original image proportions, enters the caption and submits Share once. If Instagram changes its interface or does not provide a verified publication receipt, the app reports the failure rather than assuming success or submitting again. A login cannot be guaranteed until verified on the intended account.

If preparation fails before Share, history identifies the failed step. Opening the browser view immediately afterwards preserves that editor for inspection. Close the browser view before returning the failed item to the queue. A result marked uncertain must first be checked on the Instagram profile; do not blindly send it again. Resume scheduling after closing the diagnostic browser view if it was previously enabled.

New installs and disconnected direct connections without a saved session use browser sign-in. Working direct and official API connections are preserved during updates. **Disconnect** removes the app's private browser profile and pauses publishing.

## Optional direct client connection

1. Select the direct connection method in the app's Instagram settings.
2. Enter the username and password for the intended account and start the connection.
3. If Instagram requests two-factor authentication, enter its current verification code. The pending login expires after ten minutes; start again if it expires.
4. If an account checkpoint is required, complete it in the official Instagram app or website, then reconnect here.
5. Check the displayed account, queue and next calendar event before enabling publishing.

This connection uploads image data directly from the app. It needs no public domain, Meta application or Creator/Business account. It uses the [unofficial instagrapi client](https://github.com/subzeroid/instagrapi); Instagram can request revalidation or limit automated access.

The password stays only in memory during login and, if needed, the pending two-factor step. It is not saved to disk. The authenticated session is stored in private app data and reused after restart. Expired or rejected sessions require a new login. Account verification and upload failures are shown in the dashboard rather than handled by repeated blind login or publication attempts.

## Optional official Instagram API

The advanced official connection is separate from browser and direct login. It requires an Instagram **Creator or Business** account, a Meta application and public HTTPS for media and the OAuth callback. Instagram Login does not require a linked Facebook Page. For this method, enter the Instagram password only on Instagram's authorization page.

1. Create a Meta application with the Instagram product and Instagram Login in [Meta for Developers](https://developers.facebook.com/). Add the account you own or manage as an app user/tester and accept any tester invitation in Instagram.
2. Configure public HTTPS as described below. Register its exact OAuth redirect URI in Meta: the public base URL followed by /oauth/callback.
3. Select the official connection method, then enter the public media base URL, Instagram App ID and Instagram App Secret. Keep the secret on the device; do not put it in Git or screenshots.
4. Start the Instagram connection, sign in to the intended account, and grant instagram_business_basic and instagram_business_content_publish.
5. After returning, verify the displayed account. Review the queue and calendar before enabling the scheduler.

Accounts owned or managed by the app owner and added in Meta can use Standard Access. Serving other people's accounts requires the corresponding Advanced Access and Meta review.

Manual connection accepts a valid long-lived **Instagram User access token** for the same Instagram Login flow. Facebook Page and obsolete Basic Display tokens are not interchangeable. Long-lived tokens need renewal before expiry. Revoked permissions or an expired token require reconnection. The app must be running to execute publishing and renewal work.

### Public HTTPS for the official method

Meta downloads each photo from a URL. A local path, private network address or authenticated Home Assistant Ingress URL cannot provide that download. This section is unnecessary for browser and direct login.

| Port | Purpose | Access |
| --- | --- | --- |
| 8099 | Queue, calendar and settings | Home Assistant Ingress or local administration |
| 8098 | Temporary media links, OAuth callback and endpoint identity check | Public HTTPS reverse proxy |

For Home Assistant, assign the optional 8098/tcp container port to a free host port, then point an existing HTTPS reverse proxy at it. Host mapping is disabled initially. Do not forward port 8099 to the internet.

With the standalone Docker command above, port 8098 binds to the Docker host’s loopback. A proxy running in another container needs a shared Docker network or another appropriate route. This Caddy example applies only when Caddy runs directly on the same Docker host:

~~~caddyfile
ig-media.example.com {
    reverse_proxy 127.0.0.1:8098
}
~~~

Replace the example domain with your own domain, DNS and public HTTPS. Set https://your-domain.example as the app's public base URL and register https://your-domain.example/oauth/callback in Meta. Do not use an /api/hassio_ingress/ address.

The public listener provides only a limited endpoint identity response, the OAuth callback and unguessable time-limited image links. It does not provide the queue dashboard, account settings or directory listings. OAuth callbacks require a valid one-use login state. Meta must be able to access images without an additional proxy login.

Before enabling publication through the official connection, the app checks that the HTTPS address reaches this installation's media listener. Verify the first real publication to confirm Meta's download and account permissions.

## Use an existing Home Assistant calendar

Select **Home Assistant** as the schedule source. The app loads available calendar entities through the Supervisor. Choose the existing calendar entity intended for publication.

If no calendar exists, add **Local calendar** under **Settings → Devices & services → Add integration**, give it a name, then refresh the app's calendar list. See the [Home Assistant Local calendar guide](https://www.home-assistant.io/integrations/local_calendar/).

For one post daily at 16:00, create a **timed event with daily recurrence**, starting at 16:00 in the intended time zone, such as Europe/Prague. Each event start consumes one item from the front of the queue. All-day events are ignored. Event titles are shown for orientation and do not select a particular photograph.

Edit event times and recurrence in Home Assistant or the original calendar provider. This app only reads them. Use a calendar dedicated to publication so ordinary appointments do not become posting instructions.

The week controls load the selected seven-day range directly; they are not limited to the next fourteen posting slots. A failed calendar read is displayed as an error, not an empty schedule. The **Open Home Assistant calendar** link is available inside Home Assistant. This view does not create or modify events.

Check upcoming events, time zone, account and queue before enabling publication. If Home Assistant cannot provide the selected calendar, the app must not switch silently to the internal schedule.

The scheduler checks a short due-time window. It does not replay a day's backlog after a long outage. Keep the app running for scheduled starts; inspect history before adding replacement events after an interruption.

## Companion Stories

With **Browser sign-in**, enable **Settings → Stories for your posts** to publish one companion Story after each confirmed feed post. The card uses a 1080 × 1920 gradient template, preserves the complete feed composition and includes editable brand, headline and footer text. The preview uses saved settings and never publishes. Stories use the mobile view of the same private Chromium session; feed publishing restores the desktop view.

The mobile editor uses the same 9:16 proportions as the exported card. The app rejects stretched image previews or mismatched canvas proportions before Share. The complete feed image is scaled uniformly within the template, including square and landscape posts. These checks alone do not verify final playback on Instagram.

Put `/nostory` on its own line, or as a separate whitespace-delimited word, in a Home Assistant event's **description/notes** to skip that event's Story. The command is case-insensitive. Event titles and strings such as `/nostory_extra` do not disable Stories. The feed post and all calendar times remain unchanged. A recurring event's description applies to the occurrences returned by Home Assistant; edit an individual occurrence when the exception should apply only once.

The manual **Publish next now** preview also offers a Story checkbox. Its choice is fixed when submitting that request. A Story failure does not repeat, unpublish or return its feed post to the queue. The Story has an independent status in History. Retry only a confirmed pre-send failure; if the result is uncertain, inspect Instagram and record what happened before retrying. Stories normally expire on Instagram, so an expired link does not prove that a Story was never sent.

Existing history is not automatically backfilled. Use **History → Add Story**, review the archived post and destination account, then explicitly confirm the single Story. This action can create a missing Story even when automatic Stories are disabled. It never sends a new feed post, and repeating the same creation request does not create a second Story. Direct/API feed connections do not currently provide this browser Story workflow.

The exported card points viewers to the profile. It is an image announcement, not a native clickable feed-share sticker. The app only reports a confirmed Story after receiving its own publication receipt; a preview or successful feed post alone is not proof of a Story.

## Optional internal schedule

The internal weekly and one-off scheduler is an explicit alternative. Select it only if you want this app to manage times itself. Its initial rule is daily at 16:00 in Europe/Prague; it is not a second concurrent source while Home Assistant is selected.

Weekly times use an IANA time zone. Nonexistent local times during a spring clock change are skipped; the first occurrence is used when an autumn change repeats an hour. A 16:00 rule stays at the same local time across seasonal changes.

## Publication results and recovery

An attempt is recorded before sending. A known successful post is removed from the active queue and retained with history and archived files. If the response is ambiguous, automatic retry is blocked.

When an attempt requires review, inspect the Instagram profile. Record either the verified post URL or a note confirming it was not published before returning it to the queue. A network error does not prove publication failed.

Missing files, invalid captions, rejected sessions and Instagram processing errors can block the queue. Resolve the reported problem before continuing.

## Backups, updates and removal

Before an update, pause publishing and wait for any active attempt to finish. Create a Home Assistant backup that includes this app’s private data and the shared queue/archive files. Files on separately mounted storage need their own backup; do not assume an app-only backup contains `/share` or `/media`. Private state includes authenticated sessions, so protect backups as account access.

Update the existing app from its existing repository source. Keep the same slug, `queue_dir` and mounts; do not install a second copy to switch between repository URLs with and without `.git`. After restarting, check settings, account, queue, history and the next event before resuming. Language preferences are stored in the client browser, separately from app backups.

For rollback, stop publishing and restore a matching backup of both private state and managed files. Restoring an older backup can reintroduce posts already published since it was created. Review Instagram and publication history before enabling the scheduler; never replay an uncertain attempt blindly.

To remove the app, pause publishing, resolve any running attempt and back up files you want to keep. **Disconnect** removes the saved browser session before uninstalling. Treat uninstallation as removal of private app data. Shared queue, archive and import files may remain on their mounted storage; review those copies separately instead of assuming they were erased. Original source photos should always stay outside the managed queue.

## Use and support

This is an experimental, independent app; it is not an Instagram or Meta product. Use only accounts and media you are authorized to manage. Instagram can require additional verification or change its interface, so login and publication must be checked on the intended account.

Report reproducible app problems through [GitHub issues](https://github.com/Jirkas-prog/home-assistant-addons/issues). Include the app version, connection method and a redacted error message. Do not attach account credentials, authenticated browser profiles, access tokens or private photos. No project license is declared for this app in the repository; contact the [maintainer](https://github.com/Jirkas-prog) before reusing or redistributing its source.

## Validation scope

Automated checks cover queue integrity, scheduling, request authorization and simulated publication. They do not verify a real Instagram login or post. Validate the intended account connection and first authorized publication on the target installation.

## Technical references

- [Home Assistant local apps and repositories](https://contributors.home-assistant.io/apps/how-apps-work/)
- [Home Assistant app configuration](https://contributors.home-assistant.io/apps/reference/configuration/)
- [Translating Home Assistant app configuration](https://contributors.home-assistant.io/apps/guides/presentation/#translations)
- [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/)
- [Supervisor API access](https://contributors.home-assistant.io/apps/guides/communication/)
- [Home Assistant calendar REST API](https://contributors.home-assistant.io/core/internals/rest-api/)
- [instagrapi documentation and session persistence](https://github.com/subzeroid/instagrapi)
- [Instagram Login and token lifecycle](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login)
- [Instagram content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing)
- [Instagram photo specifications](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)
- [Instagram container state](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-container)
- [Instagram publish responses](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media_publish)
