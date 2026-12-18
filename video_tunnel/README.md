# Immich Expander

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/video_tunnel/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[All apps](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Changelog](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/video_tunnel/CHANGELOG.md) · [Manifest](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/video_tunnel/config.yaml) · [Desktop clients](https://github.com/Jirkas-prog/immich-expander-clients#readme)

[![Add this repository to My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Open Immich Expander in My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_video_tunnel&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Add the repository once, then open the app and confirm installation in Home Assistant. [Already using the .git URL?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_video_tunnel&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Requires the Immich app from Alexbelgium. Pair a computer and run a test video before assigning jobs.

### When a video waits

The router checks the original and the output folder before assigning an encoder. If the source disappears while waiting, the router checks again before dispatch and at 15-second intervals. History distinguishes a missing file in an accessible folder from an inaccessible path, an unavailable output folder and missing local software. Immich receives a failed attempt and can process the next video. The router preserves existing outputs and the normal retry policy.

Open **Offloading** to see conversions and waiting videos separately. A waiting row identifies the video, elapsed wait, scheduling reason and any failed devices. The video watchdog also counts routers that are preparing or finishing a transfer. They are protected from recovery while alive.

If a remote encoder exits, loses a transfer or returns an invalid file, another eligible device can take over immediately. If none does, the original device is eligible for one more encoding attempt after 20 seconds. Health checks and busy replies do not consume this attempt. The optional **Retry once** watchdog can requeue eligible failed jobs. Check **History** for the last result, attempt count and available error category.

An unreachable computer is skipped for up to 15 seconds across jobs. The router checks the next eligible device in the configured order. If all eligible devices are busy, paused or offline, the job stays active in Immich and shows a waiting reason in **Offloading**. Waiting has no deadline. Resume a device or allow a fallback to continue. Changes to the plan apply while waiting. The router checks the media every 15 seconds and again before dispatch. Missing files, incompatible plans and exhausted attempts still return errors.

On Linux, two 4K HEVC streams can exhaust a small systemd service memory budget even with hardware encoding. The VA-API route sets the decoder thread count before the input. Check `systemctl show immich-expander -p MemoryMax -p MemoryPeak -p NRestarts` and `journalctl -u immich-expander --since today` for `oom-kill` if multiple transfers end together.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/video_tunnel.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/video_tunnel.png" width="780" alt="Immich Expander AI tasks with sample data"></a><br><sub>Screenshot with sample data. Select the image to enlarge it.</sub>
<!-- app-directory:end -->

Download [desktop clients for Windows, Linux and macOS](https://github.com/Jirkas-prog/immich-expander-clients/releases). Install the companion on each computer separately. Each installation generates its own pairing code.

Home Assistant ingress app for the Alexbelgium Immich app. The [Windows companion](https://github.com/Jirkas-prog/immich-expander-clients/tree/main/windows) tests NVIDIA NVENC, Intel Quick Sync, AMD AMF and CPU encoding. The [Linux terminal companion](https://github.com/Jirkas-prog/immich-expander-clients/tree/main/linux) tests NVENC, VA-API and libx264. The [macOS terminal companion](https://github.com/Jirkas-prog/immich-expander-clients/tree/main/macos) uses libx264. All three use ffmpeg-over-ip 7.0.0 to read the selected input and return an encoded MP4. Source videos stay in Immich. Resolution, bitrate and queue concurrency come from Immich.

## First launch and help

Choose English or Czech. The five-step setup guide checks for an Immich installation, offers a computer client, walks through pairing and routing and explains how to verify one conversion. You can skip the PC steps for local encoding or dismiss the guide if you only need watchdogs or scripts. The current step is shared by administrators of this installation. Existing installations keep their settings and open as usual.

Open **Help → Setup guide** to start again. Search Help for connection issues, idle computers, missing progress, queue limits, watchdogs, scripts and reverting to the local encoder. Opening the guide does not start conversions or change the saved routing policy. Treat pairing codes as private keys and never expose the encoder port to the public internet.

## Navigation

**Overview** shows the device fleet, watchdog status and scheduled Lua scripts. Enabled scripts with errors appear first. Select a watchdog or script to open its settings. Select any computer, including Home Assistant, to see permission, current readiness, the video limit and statistics above that device’s jobs and history. The top search (Ctrl+K) finds computers, scripts, watchdogs, help topics and settings. On small screens the menu opens the sidebar.

**Add-on settings** groups language, browser refresh and Immich permissions. Language is shared. Each browser can refresh every 3, 5, 10, 15 or 30 seconds. This does not change monitoring or Immich concurrency. **Offloading → Devices and pairing → Download and set up a client** includes installation and verification steps for each platform.

## AI offloading

1. Install [desktop companion 0.11.0 or later](https://github.com/Jirkas-prog/immich-expander-clients#readme) on each trusted computer. Pair it and start the Immich machine learning container matching your server version. Only publish its port on the computer's loopback interface. Verify that `http://127.0.0.1:13003/ping` returns `pong`.
2. Enable the required tasks on each computer. Set a shared AI limit that leaves memory for video encoding. In **Offloading → AI tasks**, open each task and review its allowed computers, priority, backup group and per-device limit. Check these rules before connecting. The initial selection comes from the assigned video computers.
3. Link the Immich settings API key under **Encoding rules** and allow settings changes. Choose **Connect Immich** in **AI tasks**. The app saves the current list of machine learning URLs and puts its internal address first. It leaves the original URLs available for fallback. It does not change queue concurrency.
4. Run a smart search or process missing items in Immich. Cards count completed requests on paired computers since the app started. They show a rolling minute and ten minutes of history in memory. An image may generate multiple requests. Face grouping runs in Immich.

Image previews and search text travel over the internal Home Assistant network to Expander. It authenticates and encrypts the connection to each paired computer. The local model service receives the request over loopback. Keep the computer private and trusted. Models may download on first use.

The switches control remote processing. If a task is disabled or no computer can serve it, Immich can use the next machine learning URL. A failed request can temporarily lower the priority of Expander until the next health check. Before disconnecting the API key or removing Expander, choose **Restore original URLs**. If the URLs have since changed in Immich, inspect them manually before restoring.

### Adjust AI capacity on one computer

Open **Offloading → AI tasks → Device usage** and select the computer. Change the task limits together and save the rules. With one slot each for smart search, face detection and OCR, the computer can handle three requests at once. If you turn off OCR, the sum drops to two. Backup assignments count toward potential capacity but receive work only according to the routing order.

The computer must also allow the tasks. Its shared AI limit is a local ceiling. To raise it on Windows, open **AI offloading → Shared AI limit**. On Linux use `sudo immich-expander ai --max-ai 3`. On macOS use `python3 expander_macos.py ai --max-ai 3`. These examples allow up to three requests. The number of active requests also depends on the jobs Immich sends. Changing these limits leaves the Immich queue settings and video limits intact.

## Parallel video encoding

Open **Offloading → Encoding rules** or select **Who can encode?** on the Offloading overview. Drag devices between the two lists or use the move controls. Within each list the first device has the highest priority. Save the rules to apply them to new conversions. Transfers already running finish on their original device. Thumbnails always run locally.

- **Parallel** devices can encode together. Each video goes to the first available compatible device with a free slot.
- **Solo** devices take turns by priority. Only one device from this list can work at a time. It can run multiple videos up to its own limit. If it fills up, the next video waits. A lower-priority device can take over if the preferred device is unavailable and has finished its work.
- Choose whether the lower list can help when all upper slots are occupied, or only when no upper device is available. For example, with two computers limited to four and two videos and a single-slot Raspberry Pi below, the first option lets the Pi take a seventh video. The second keeps it idle while either computer is available.

Actual assignments depend on availability, format support and concurrent reservations. Each enabled device can run 1–8 videos. The local default is 1. Disabling a device for this installation retains its place and pairing. Temporary pauses and network outages leave the configured queue capacity unchanged.

Open **API key setup wizard** (Immich 3.2+). Generate a restricted key using a temporary Immich sign-in, or import a key created under Immich Account settings. Select exactly `adminConfig.read` and `adminConfig.update`. The wizard verifies the key. Automatic renewal verifies its replacement and revokes the preceding key. When importing a replacement manually, retire the old key in Immich.

**Allow Expander to change the Immich video queue** controls automatic configuration writes. With writes enabled, Expander synchronizes the visible concurrency to the sum of assigned limits, verifies the result, and retries after connectivity failures. With writes disabled, it reads the actual queue limit and warns when internal routing settings change. If offloading is disabled, only local slots count. **Disconnect** restores the pre-link concurrency only when writes are allowed and the queue still uses the last synchronized value.

## Live computer status

**Offloading → Overview** lists active videos, progress, encoder names and time estimates. **Devices and pairing** shows a live card per computer. Select a device for its details. Connection means the add-on and desktop proved possession of their pairing key. Encoder readiness also requires a working FFmpeg server and a working encoder on the computer. Active conversions count video encoding sessions. Send and receive show tunnel bytes per second from Home Assistant's perspective. The desktop displays the opposite directions. Pausing encoding keeps status available on networks permitted by the desktop policy.

The add-on polls paired computers about every three seconds, including while its page is closed. Monitoring uses the configured TCP port. Desktop 0.2.0 or later provides the measurements. A missed probe hides unverified speed and readiness figures. The add-on can still display locally recorded video progress. If local readings also fail, it labels the last position as delayed and holds it for up to 45 seconds. A confirmed empty list clears progress immediately. Delayed video data offers no time estimate or skip action.

Each computer card shows the source filename, encoded playback time and, where the duration is known, a percentage. Both views use the same router measurements. The table shows completed videos per minute and seconds of video encoded per wall-clock second for the last 1, 5, 10, 30 and 60 minutes. Overlapping conversions contribute independently. Idle time is included. A failed attempt can contribute processing time but never a completion. Early averages use the available time since the first measured remote attempt. Raspberry Pi fallback conversions are outside the computer's statistics.

The router keeps its measurements in `activity.sqlite3` inside the managed configuration folder. The desktop receives its own readings over the existing authenticated pairing. History survives restarting either application. The new router measures conversions started after the update.

The hourly total above the device cards in **Offloading → Overview** counts successful conversions across all connected Immich installations during the last 60 minutes. A video counts when its output is saved, even if its encoder later disconnects. Failed attempts, skipped videos and active transfers do not count. The total refreshes with the device cards and is independent of the 200-entry history limit.

### Progress, history and pausing

The device detail and the Windows encoder show elapsed time and estimate the remaining encode time from that video's last 30 seconds. The estimate appears after four seconds of observations and clears after ten seconds without progress. Final output transfer or container finalization can add time.

Open **Offloading → History** for the last 200 results per Immich installation. Each entry shows the final encoder, total wall time including fallback attempts, result, input/output sizes and reasons for routing to another computer or the Raspberry Pi. The size difference describes the web copy and potential playback transfer savings. Immich keeps its original. The paired desktop also sees the last 15 results in which it was involved. Earlier versions' aggregate measurements cannot be converted into a per-file history.

**Finish jobs and pause** on a computer's card excludes it from subsequent routing decisions while its existing streams finish. The desktop reports when the last transfer has closed. Its own encoder tab and tray implement a separate local pause. Resume at the place that requested the pause. The router can send new videos to the next assigned computer or the Raspberry Pi during the pause.

## Pair and install

1. Install Immich Expander from this Home Assistant repository and open its web interface as an administrator.
2. On Windows, install the [desktop client](https://github.com/Jirkas-prog/immich-expander-clients/tree/main/windows) and follow its setup guide. Select the home network or enter the home gateway MAC. For a stable endpoint, enter the Raspberry’s Tailscale IPv4, save, and copy the credential even while away.
3. Open **Offloading → Devices and pairing → Pair computer**, name the computer and enter its credential. Repeat for each computer. Under **Offloading → Encoding rules**, add computers to this installation, choose their groups, adjust the priority and save. Saving the assignment installs the client and router inside the selected app's public configuration.
4. In the Immich app configuration, record any previous `FFMPEG_PATH` value and add `FFMPEG_PATH=/config/video-tunnel/route.py` to `env_vars`. Save and restart only Immich when its current encode is finished.
5. Process an H.264 video using software transcoding in Immich. The router tries eligible encoders in the saved order. If a computer is unavailable or authentication or transfer fails, it tries the next eligible device. Check the actual assignment and transfer result in **Offloading → History**.

An update imports each original single-computer pairing and keeps its enabled state. The previous notebook becomes first in its task. A paired computer can be assigned to several installations. Removing it from a task keeps the pairing. To erase its credential, first remove and save all its assignments, then open the device and unpair it under **Connection and pairing**.

The router uses the original FFmpeg for thumbnails, FFprobe is unchanged, and unsupported codecs or software options run locally. Local FFmpeg must be available at `/usr/bin/ffmpeg` and Python 3 on PATH. The client is built from checksum-verified v7.0.0 sources. Its file handler exposes two virtual names backed by descriptors for the source and staged MP4. Remote directory operations are denied. TCP 5050 must be reachable privately from the Home Assistant host. The pairing credential is reusable and should be handled as a password. Use only a trusted private network. The app needs write access to app configurations for setup. It requires no Docker socket or host reboot.

## Remove

Pause the tunnel to route new work locally while retaining the credential. Resume at any time, or complete removal to erase the credential. Wait for the current video to finish. Restore the original environment value (remove the entry if it was absent), save and restart Immich. Test a video, confirm the restore in Immich Expander and remove its managed files. Then uninstall the Home Assistant app. Uninstalling the app alone does not run the removal wizard.

## Language

Choose English or Czech on first open. Add-on settings changes the language for this installation. The existing Video Tunnel slug, pairing and Immich router path are preserved on upgrade.

## Watchdog

Expand a card for its policy, last heartbeat, recent events and settings. The switch controls actions independently of the card. Thumbnail recovery verifies a stalled batch across a PostgreSQL restart and permits a single worker recovery per database start. Retry failed jobs requeues eligible jobs once after the cooldown. Queue concurrency is read from Immich. Automatic actions are opt-in.

**Stuck video conversions** compares individual active video attempts with actual local and offloaded processes every minute. Automatic recovery requires a live queue lock, unchanged progress, evidence of completion or database interruption and no matching encoder or router for the entire observation period (15 minutes by default, configurable from 1 to 120). A long encode, missing PC heartbeat or unrecognized job cannot justify a restart. The agent checks metadata without opening the original video.

The first report shows active slots with no matching encoder or router. The watchdog needs consecutive observations before acting. Choose one minute for the shortest confirmation window. A free encoder alone does not prove a stalled job.

**Retry a stalled video on another encoder** is optional and off by default. Enable it under **Watchdogs → Stuck video conversions**, together with automatic recovery. The router checks local and remote conversions about every 15 seconds, including after the first frame. Any change in decoded media time, frame count, reported bytes, input or output offsets, file identity, size or modification time resets the observation. This includes in-place MP4 rewrites. A network keepalive alone cannot reset the timer. The timeout is the observation period or five minutes, whichever is longer.

The router verifies the attempt again and checks for a different eligible encoder with a free slot. A remote PC must report that it accepts work. When a full PC cannot confirm this, recovery waits to avoid interrupting an intentional pause. A stopped local process, incomplete evidence, a change to the routing plan or the FFmpeg end marker prevents this intervention. If the checks pass, only the stalled attempt stops. The next encoder starts the video from the beginning and the scheduler rechecks capacity. The original and any previously published output stay intact until a replacement is ready. History shows the failed attempt alongside the final outcome. Existing attempts keep the router version they started with.

When all slots are occupied, fresh work can yield for up to 20 seconds so the watchdog has a chance to check the next opening. This window is limited to once every five minutes per pending attempt. Offloading shows the wait reason. Existing conversions keep running and no concurrency limits change.

If PostgreSQL restarted within 90 seconds after a job began, the job may have stalled before an encoder started. The agent checks the server start time and verifies that the asset is a live video with a readable, nonempty original. A change to the original, lock status, attempt or database start invalidates the observation. The agent keeps dispatching work until every job without an encoder or router is verified.

The agent first checks the timestamped success log for the exact asset. If that entry is missing it can use a stable final MP4 written after the attempt began. It checks the generated preview layout, owner and asset identifiers, file identity, video track and duration using PostgreSQL and ffprobe. Missing, changing or unsupported outputs cannot qualify on their own. Monitor-only mode collects evidence without taking action. Enabling recovery can act on an already observed stall.

The agent temporarily pauses video intake using the installed BullMQ pause command and lets existing conversions finish. It checks every 15 seconds. After 30 minutes with no decrease in active jobs or two hours total, it restores intake and waits an hour before another attempt. Backup, a changed attempt, an unrecognized process or manual intervention prevents recovery. A heartbeat timeout releases the agent's own pause after 75 seconds. A separate receipt allows cleanup after an interrupted process. A manual pause or missing history is never overridden. If the pause history is unavailable, inspect the queue manually.

Only the Immich background worker service is restarted. Other background work can be retried. Immich handles stalled jobs normally. The agent does not remove jobs or locks and does not change concurrency. It verifies the new worker, release of the original attempts and a completed video or an empty queue. Unverified attempts block further restarts. Look for **Worker needs attention** if verification takes over 15 minutes.

The optional execution agent runs in Advanced SSH & Web Terminal on installations where the administrator has already granted terminal access to Docker. The web add-on has no Docker socket. Agent reports and settings live in the Expander's persistent private data. If the Expander is unavailable, the agent skips new actions. One Immich, PostgreSQL and Expander instance must be identifiable on the host. For this integration the PostgreSQL app slug ends in `_postgres_latest`. The current recovery check supports Immich's BullMQ queues and the `svc-microservices` service.

Updating the add-on does not replace a separately installed Terminal agent. Use the existing directory for an upgrade, keep the receipts and replace the video watcher only when it is not managing a pause. From Advanced SSH, copy the packaged agent into a private persistent directory and test it:

```sh
unit=$(docker ps --format '{{.Names}}' | grep -E '^(app|addon)_[a-z0-9_]+_video_tunnel$')
mkdir -p -m 700 /data/immich-expander
docker cp "$unit:/app/agent/." /data/immich-expander/
python3 /data/immich-expander/postgres-recovery.py --inspect
python3 /data/immich-expander/video_recovery.py --inspect
python3 /data/immich-expander/video_recovery.py --test-drain
```

The video inspection is read-only. The drain test uses temporary isolated queue keys and checks the installed BullMQ implementation, queue ordering and manual overrides. Run it before enabling video recovery. Unsupported queue commands prevent automatic recovery.

Start the following commands from the terminal add-on's startup configuration. When migrating existing watchers, replace their launch commands and preserve the recovery receipts in the same agent directory. Keep a single running instance of each watcher. Enable the desired policies in Watchdog and verify the heartbeat shown on each card.

```sh
nohup python3 -u /data/immich-expander/postgres-recovery.py </dev/null >>/data/immich-expander/recovery.log 2>&1 &
nohup python3 -u /data/immich-expander/video_recovery.py </dev/null >>/data/immich-expander/video-recovery.log 2>&1 &
nohup flock -n /tmp/immich-retry-once.lock python3 -u /data/immich-expander/retry.py </dev/null >>/data/immich-expander/retry.log 2>&1 &
```

## Custom scripts

Scripts run in Lua 5.4 and have access to `params`, `context.encoders` and `context.watchdogs`. Use `print` or return a value for the output shown on the card. Set the interval in minutes and turn on the card for automatic runs. **Test run** runs the saved version once. Execution is isolated from the filesystem, network, shell and pairing credentials. CPU time is limited to one second and output to 4 KB per run. Settings, source and the latest result survive add-on updates.
## Original video paths

Live progress and new history entries show the original media file. Use **Copy path** to locate it. To display Windows paths, set `windows_paths` in the Home Assistant app configuration. Each entry maps an absolute `source` directory visible to Immich to a Windows `destination`, such as `M:\` or a UNC share. The most specific matching directory wins. History records the location at the end of the conversion.
