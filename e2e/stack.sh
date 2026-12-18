#!/usr/bin/env bash
# Starts ovos-messagebus and ovos-gui 1.6 with visage's GUI-1 adapter (ovos-gui-plugin-visage) for the
# end-to-end test, and waits for the adapter's port 18182. Logs go to /tmp/ovos-bus.log and /tmp/ovos-gui.log.
set -euo pipefail
mkdir -p ~/.config/mycroft
cp "$(dirname "$0")/mycroft.conf" ~/.config/mycroft/mycroft.conf
ovos-messagebus > /tmp/ovos-bus.log 2>&1 &
sleep 3
ovos-gui-service > /tmp/ovos-gui.log 2>&1 &
for _ in $(seq 60); do
  if (echo > /dev/tcp/127.0.0.1/18182) 2>/dev/null; then echo "ovos-gui is up on 18182"; exit 0; fi
  sleep 1
done
echo "ovos-gui did not start"; cat /tmp/ovos-gui.log; exit 1
