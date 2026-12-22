# 0.1.1

- Publish the SMART measurement time through MQTT so Home Assistant can distinguish a new check from a repeated message with the same result.
- Explain system disk restrictions with protection enabled.

# 0.1.0

- First experimental release for Home Assistant OS with an English and Czech dashboard.
- Read SMART data from selected physical disks. Report standby and unsupported drives separately from known health results.
- Store the check interval and drive bindings locally. Confirm changed hardware before assigning it to an existing label.
- Offer MQTT discovery for Home Assistant and Drive Backup using the configured broker.
