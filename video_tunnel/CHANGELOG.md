# 0.21.2

- Keep live device counts and capacity up to date after closing the AI limit editor. Keyboard focus stays on the same computer while the readings change.

# 0.21.1

- Adjust smart search, face detection and OCR limits for a computer together from **AI tasks → Device usage**. Save all three rules in one step.
- Show how enabled task limits add up, including the effect of disabled tasks, unavailable computers and the shared limit on the client. A computer at its effective limit is shown as busy.
- Let short requests use the available device slots. Keep an independent memory budget for buffered previews and let active requests finish when limits are lowered.

# 0.21.0

- Route smart search, face detection and OCR independently to paired desktop clients 0.11.0 or later. Each task has its own switch, priorities, parallel group, backups and limits.
- Show device readiness, active slots, the last minute of completions and ten minutes of activity in English and Czech. Use the new sidebar to navigate between AI tasks, video encoding and watchdogs.
- Keep original machine learning URLs available for fallback and restore them on request. Encrypt and authenticate requests between Expander and the desktop client. Wait briefly for a busy computer before returning a request to Immich.

# 0.20.8

- Keep the original video job while eligible encoders are busy, paused or temporarily offline. Waiting for capacity no longer fails after five minutes.
- Share offline checks between jobs for up to 15 seconds. Skip unreachable computers before reserving a slot and continue in the configured order, including fallback rules.
- Keep waiting jobs visible during status checks and let a stalled conversion request priority even after a long wait. Preserve device limits, retry limits and media checks.

# 0.20.7

- Extend the optional stalled-video retry to the middle of remote and Raspberry Pi conversions. The existing switch and timeout are preserved.
- Check frame count, media time, reported bytes and real file activity. In-place MP4 rewrites count as progress. Wait for a different eligible encoder before retrying the affected video from the beginning.
- Preserve existing outputs, prevent the same job from returning to a stalled encoder and show the reason in History in English and Czech.
- Give a pending handoff up to 20 seconds of priority over new jobs once per five minutes. Show the wait reason in Offloading.

# 0.20.6

- Show missing encoder assignments on the first watchdog report and explain which running transfers are delaying recovery. The observation period now supports 1 to 120 minutes. Existing choices are preserved. Update the optional Terminal agent before selecting less than five minutes.
- Optionally retry a remote transfer on another available encoder if the input stops moving before the first frame. The router checks actual file positions for at least five minutes and verifies that the PC is accepting work. Other conversions and original files are left alone.
- Show a separate transfer-stall reason in Czech and English.

# 0.20.5

- Removed the simulation panel. The two device lists now use the full width of Encoding rules.
- Check video paths before assigning work and while waiting. Missing input, storage and encoder files now have distinct messages in History. No failed attempt counts as a conversion.
- Avoid aborting a transfer when a routine skip check briefly encounters a busy activity database.
- The video watchdog can verify jobs interrupted before encoding by a PostgreSQL restart. It keeps dispatching while evidence is incomplete and gives a progressing batch time to finish. Update the optional Terminal agent as described in the README to enable this change.

# 0.20.4

- Added English and Czech labels for app settings in Home Assistant.

# 0.20.3

- Offloading now shows the number of videos successfully converted across all devices in the last 60 minutes above the device cards. Incomplete readings are marked as stale.
- Count a local conversion only after its output file has been saved successfully.

# 0.20.2

- Show the same occupied slot count in the device card, details and scheduling rules. A connected client with two active streams and a delayed one-job report now shows both occupied slots.

# 0.20.1

- Record when a draining computer was bypassed, including during local fallback. Help now explains the retry and waiting limits and how to check a Linux memory kill.

# 0.20.0

- Limit VA-API software decoding to one thread per input. This keeps simultaneous 4K HEVC jobs within the tested Linux worker memory budget without changing resolution, bitrate or device slots.
- A failed remote conversion gets one more chance on that computer after 20 seconds if another encoder has not taken it. The router releases stalled requests after five minutes of accumulated waiting. Encoding time does not count towards this limit.
- Offloading separates active conversions from waiting videos and shows the reason, wait time and per-device failures. History records diagnostic categories without storing raw FFmpeg logs.
- Update the Terminal video watchdog agent with this release. It counts real encoder and transfer processes separately from requests still at the router. Both protect active work against restarts.

# 0.19.0

- Organize encoding devices in two ordered lists. Parallel encoders fill their slots by priority. The lower list selects one device at a time, either on overflow or when no eligible parallel device is available.
- Move devices, edit limits and preview a batch before saving. Simulations stay separate from live readings. Each installation remembers its own device switches. Physical computer limits remain shared.
- Existing configurations retain their order and limits. A Raspberry Pi previously placed last appears as the single overflow encoder. Running transfers can finish on the device that started them.
- Includes the 0.18.2 video watchdog. Its Terminal agent can stay running during this update.

# 0.18.2

- The Terminal agent now preserves the observation interval for verified, unchanged video files across log retries. It still checks the file at every sample and resets the timer on any change. Update the video watchdog agent with the add-on.

# 0.18.1

- When older success logs have rotated, an unchanged, verified final video from the same attempt can also confirm the stall. The details distinguish log and MP4 evidence. Update the optional Terminal agent to use this check.
- Correct the displayed version in the sidebar.

# 0.18.0

- Watchdog can now identify video jobs that still hold a worker slot after encoding succeeds. See matching encoders, job IDs, elapsed observation time and recovery history. Each attempt is checked independently.
- Optional recovery waits for running conversions, respects backup and manual pause states, and verifies worker replacement and queue progress. The default observation period is 15 minutes.
- Existing installations retain their policies. Install the new Terminal agent as described under Watchdog in the README, check its report, then enable automatic recovery.

# 0.17.1

- Connection checks distinguish a full computer from a pause in Expander. A busy encoder reports its current occupancy and skips test conversions until a slot is available.
- The offline message no longer assumes that local encoding is allowed.

# 0.17.0

- New installations open a five-step setup guide after language selection. Return to the saved step or skip the guide. Existing installations keep their settings.
- Open **Help** to search eight setup and troubleshooting topics and jump to the relevant controls. Download Windows, Linux and macOS clients from their dedicated repository.
- Added checks for pairing inputs, request sizes and expired sessions. During key renewal the previous connection stays in place until the replacement passes verification.
- Protect unsaved watchdog intervals during status refresh and clear credential fields after submission.

# 0.16.0

- Open **Offloading → Encoding rules** to choose computers and Raspberry Pi together, computers only, or Raspberry Pi only.
- Place the local encoder first, between computers or last. Existing installations retain the original computer order, local fallback and slot limits.
- See current readiness, active jobs and saved priority alongside the proposed capacity. Changes apply after saving and leave running conversions in place.

# 0.15.0

- Overview shows the device fleet, watchdog status and scheduled scripts. Its live summary fetches counts without video names, paths or history.
- Offloading now groups video progress, devices and pairing, video settings and conversion history in one section.
- Select any computer or the local encoder to see encoding permission, availability, capacity and rolling statistics before its own jobs. Pause new jobs or change a limit in place.
- Open a watchdog or script directly from Overview. An unavailable reading is marked separately from a disabled schedule.

# 0.14.2

- Report a client closing the pairing check before signed status as unverified. Network timeouts still show the connection as unavailable.

# 0.14.1

- Fit the Home Assistant encoder and two computers side by side in the standard ingress view. Refresh the verified Immich queue limit alongside progress.
- Press Ctrl+K inside Expander to search. The installation guide now targets desktop 0.9.3, which retains the last confirmed batch across partial changes in parallel jobs.

# 0.14.0

- View local and remote encoders together in Overview. Follow active videos, occupied slots, verification age and transfer rates independently.
- Navigate using the left sidebar, search for a device or setting, and expand settings without clearing other open sections. Choose a browser refresh interval from 3 to 30 seconds.
- Download and set up Windows, Linux or macOS clients from Pairing.
- Keep progress visible when a desktop status check is late. Missing activity data leaves a time-limited, read-only view. A confirmed empty list clears it immediately.
- Wait for significant progress before estimating time remaining. Progressing conversions tolerate missed TCP probes over slower links.

# 0.13.0

- Allow or block Expander writes to the Immich video queue per installation. A read-only installation reports its actual limit and warns after changes to assigned capacity.
- Generate, replace or import a restricted API key in the setup wizard. Rotation checks the replacement before retiring the previous key.

# 0.12.0

- Set simultaneous video limits in Pairing and set the Raspberry Pi limit in Offloading. Multiple devices can encode together. A busy encoder passes work to the next available one.
- Link the Immich administrator configuration API to set and verify the video queue concurrency from the sum of assigned limits.

# 0.11.0

- Show and copy the original video path for live conversions and newly recorded history. Configure Windows drive or share mappings in the add-on options. Desktop 0.6.0 shows the same paths.

# 0.10.0

- Skip an individual live video from Offloading, Pairing, the Windows 0.5.0 client, or the Linux client. The router discards the partial encode and records the skip in history.
- Offloading now lists live videos on remote computers alongside local conversions.

# 0.9.1

- Verify the remote video round trip at 1280 × 720, including on VA-API devices that require a minimum height of 128 pixels.

# 0.9.0

- Pair the Linux terminal client and use its selected H.264 encoder (VA-API, NVENC or libx264) in the existing computer priority list.

# 0.8.0

- Show elapsed time and a remaining-time estimate using each video's latest progress.
- Finish active transfers before pausing a computer. Pairing displays when the desktop confirms it can shut down.
- Keep the latest 200 conversion results per installation, including Raspberry Pi fallback reasons, elapsed time, and original and output sizes. The desktop receives its latest 15 relevant results.

# 0.7.0

- Show per-video progress and rolling 1, 5, 10, 30 and 60 minute encoding speeds in Pairing and in the Windows 0.3.0 encoder.
- Keep one hour of processing measurements across app restarts and count completed videos after the returned MP4 is accepted.

# 0.6.0

- Show authenticated live connection, encoder readiness, active conversions and bidirectional tunnel rates for each paired computer.
- Show a distinct state for unavailable readings and older desktop clients. Desktop 0.2.0 supplies the live measurements.

# 0.5.0

- Pair and name multiple computers independently of any task.
- Assign an ordered list of computers to video encoding for each Immich installation.
- Try each assigned computer in order and fall back to local FFmpeg after remote failures.
- Import the current notebook and its enabled state automatically on upgrade.

# 0.4.0

- Rename Video Tunnel to Immich Expander and retain existing pairings.
- Add first-run English and Czech language selection and persistent language settings.
- Add watchdog policies, live agent reports and activity history.
- Add a Lua editor with parameters, manual runs and scheduled execution.

# 0.3.1

- Preserve the saved notebook when switching an existing installation to local processing.
- Explain normal offline fallback in the last-encode status.

# 0.3.0

- Pair an offline notebook using its stable Tailscale address.
- Verify the remote FFmpeg credential, and pause or resume without pairing again.

# 0.2.0

- Confine each encoding session to two file descriptors on Home Assistant OS.
- Prepare local processing before the notebook joins the home network.

# 0.1.1

- Keep the managed directory clean after remote encoding.
- Discover Windows connection profiles with the supported CIM provider.

# 0.1.0

- Add guided setup and removal of the Immich video router.
- Pair a private Windows NVENC endpoint and fall back to local software encoding.
