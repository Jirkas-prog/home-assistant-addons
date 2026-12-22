# Drive Health

Drive Health reads overall SMART results from selected devices and displays them through Home Assistant Ingress. It runs locally on Home Assistant OS for amd64 and aarch64. The app is experimental. It works independently of Drive Backup and does not need HACS or an external monitoring agent.

## Choose a disk

1. Install the app and leave Protection mode on. Start with an empty drive list. Only an administrator can open its Ingress panel.
2. Open **Configuration** in Home Assistant. Under **Physical drives**, add the whole disk, for example `/dev/sda` or `/dev/nvme0n1`. Numbered partitions such as `/dev/sda1` or `/dev/nvme0n1p2` do not expose the complete device. Compare the model and capacity with your storage inventory before saving. Add a short label that can be shown to other users of your MQTT broker. A label is optional.
3. Save the list and restart only Drive Health. No Core restart is required. Open the dashboard and verify each disk. Choose English or Czech and a refresh interval from 15 to 1440 minutes. The default is 60 minutes.
4. If a disk changes, the app withholds a positive result for the previous binding. Check the physical disk and its current device path before confirming a replacement. A confirmed replacement receives a new sensor ID. Reassign its new entity in Drive Backup. Linux device names can change after reconnection. Removing a disk from the configuration drops its local binding on restart.

## Reading the result

- **Healthy** means the device explicitly reported a passing SMART assessment. A passing result cannot guarantee that a drive will keep working.
- **Problem** is a negative SMART assessment, threshold failure or critical warning. Secure your files and review the drive vendor's guidance.
- **Standby** indicates a sleeping drive. The app requests a power check where supported. Some USB bridges can wake a disk even during a read.
- **Unknown** includes missing permissions, incomplete replies, missing devices, unsupported USB bridges and devices without a reliable identity. A reading can be unavailable even when ordinary files are accessible.

Drive Health uses [smartctl](https://www.smartmontools.org/) with fixed read-only command arguments and a time limit. It does not repair filesystems, launch SMART self-tests, enable SMART on a disk, mount volumes or copy files. Supervisor can block access to the Home Assistant system disk even if the device appears in the selector. Keep protection enabled. Some USB firmware blocks SAT commands. A controller may also restrict NVMe log reads. In these cases use an independent compatible monitoring tool. Keep protection enabled.

## Home Assistant sensors

For optional sensor discovery, configure the MQTT integration in Home Assistant with a Supervisor-provided broker such as Mosquitto. The app retrieves the local MQTT service settings through Supervisor. No credentials are entered in the dashboard. Without a broker, the local dashboard still works.

Each drive has a problem-class binary sensor and separate temperature, operating hours, power cycle and capacity sensors. The binary sensor has a `checked` attribute for the time of its latest measurement. The timestamp changes on a fresh reading even when the health result stays the same. The binary sensor is on for a detected problem and off for a passing assessment. Standby and unknown readings do not count as passing assessments. When necessary, use **Settings → Devices & services → MQTT** to find the actual entity ID. Home Assistant can rename an entity or add a suffix to avoid a collision.

In **Drive Backup → Checks & alerts**, choose the matching drive. Assign its SMART problem sensor and refresh the results. Recheck the assignment after a physical replacement. Compare the label, model and capacity. The backup schedule remains independent of disk-health monitoring.

## Permissions and private data

The manifest requests the Linux `SYS_RAWIO` capability to send SMART queries through selected devices. This is a powerful permission. Install only trusted builds and select only the physical devices you intend to monitor. The app does not request full hardware access, the Docker socket, host networking, Home Assistant Core administrator access or mounts of file shares. The HTTP service accepts only Ingress requests. All controls use fixed API routes. Arbitrary shell commands, custom smartctl arguments and device paths from the browser are rejected.

Drive bindings and the interval are stored in `/data/monitor.json` and included in app backups. Saved identities are salted digests. The monitoring history is not a disk backup. The app does not write serial numbers or raw SMART reports to the dashboard or MQTT. Labels and measurement values are visible to clients allowed to read the MQTT topics. Protect access to the broker and Home Assistant backups.

## Development

Build from this directory. The isolated test run uses simulated devices and a temporary data directory. It requires no physical disk, privileged container or external broker.

```sh
docker build -t drive-health:test .
docker run --rm --network none --read-only --cap-drop=ALL --security-opt=no-new-privileges \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m --tmpfs /data:rw,noexec,nosuid,size=8m \
  -v "$PWD/tests:/tests:ro" -e PYTHONPATH=/app drive-health:test \
  python -B -m unittest discover -s /tests -v
```

The build installs smartmontools from Alpine Linux and Eclipse Paho MQTT for Python from PyPI. These components retain their own licenses. The local DM Sans font files are accompanied by their SIL Open Font License in `app/static/dm-sans-LICENSE.txt`. The app uses its own implementation and does not redistribute SMART Sniffer.
