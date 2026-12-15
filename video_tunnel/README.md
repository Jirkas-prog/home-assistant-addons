# Video Tunnel

Home Assistant ingress app for the Alexbelgium Immich app. The Windows companion uses ffmpeg-over-ip 7.0.0 and NVIDIA H.264 NVENC. It transfers the selected input and returns the encoded MP4 over the LAN. Source videos stay in Immich. Resolution, bitrate and queue concurrency come from Immich.

## Pair and install

1. Install Video Tunnel from this Home Assistant repository and open its web interface as an administrator.
2. On the Windows NVIDIA notebook, install the [tray application](../video_tunnel_windows). Select the home network or enter the home gateway MAC. For a stable endpoint, enter the Raspberry’s Tailscale IPv4, save, and copy the credential even while away.
3. In the app, select the Immich installation and submit the credential. The web interface installs the architecture-specific client and router into its own managed directory inside the selected app's public configuration.
4. In the Immich app configuration, record any previous `FFMPEG_PATH` value and add `FFMPEG_PATH=/config/video-tunnel/route.py` to `env_vars`. Save and restart only Immich when its current encode is finished.
5. Process an H.264 video using software transcoding in Immich. Refresh the overview to see where the last eligible encode went. With the notebook disabled, the next video uses the local software encoder. An interrupted remote attempt retries locally with the original arguments.

The router uses the original FFmpeg for thumbnails, FFprobe is unchanged, and unsupported codecs or software options run locally. Local FFmpeg must be available at `/usr/bin/ffmpeg` and Python 3 on PATH. The client is built from checksum-verified v7.0.0 sources. Its file handler exposes two virtual names backed by descriptors for the source and staged MP4. Remote directory operations are denied. Select the local-only setup option to prepare the integration while the notebook is away. TCP 5050 must be reachable privately from the Home Assistant host. The pairing credential is reusable and should be handled as a password. Use only a trusted private network. The app needs write access to app configurations for setup. It requires no Docker socket or host reboot.

## Remove

Pause the tunnel to route new work locally while retaining the credential. Resume at any time, or complete removal to erase the credential. Wait for the current video to finish. Restore the original environment value (remove the entry if it was absent), save and restart Immich. Test a video, confirm the restore in Video Tunnel and remove its managed files. Then uninstall the Home Assistant app. Uninstalling the app alone does not run the removal wizard.
