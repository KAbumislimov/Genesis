set -e
h="$1"
mkdir -p /opt/promtail /etc/promtail /var/lib/promtail
if [ -f /tmp/promtail.bin ]; then install -m755 /tmp/promtail.bin /opt/promtail/promtail; else install -m755 "/home/$h/campus-monitoring/bin/promtail" /opt/promtail/promtail; fi
[ -f /etc/systemd/system/promtail.service ] && cp -n /etc/systemd/system/promtail.service /root/promtail.service.bak-20261223 || true
[ -f "/home/$h/campus-monitoring/promtail/config.yaml" ] && cp -n "/home/$h/campus-monitoring/promtail/config.yaml" /root/promtail-config.yaml.bak-20261223 || true
if [ -f /tmp/positions-client1.yaml ] && [ ! -f /var/lib/promtail/positions.yaml ]; then cp /tmp/positions-client1.yaml /var/lib/promtail/positions.yaml; fi
install -m644 "/tmp/promtail-$h.yaml" /etc/promtail/config.yaml
/opt/promtail/promtail -config.file=/etc/promtail/config.yaml -check-syntax >/dev/null && echo "config: OK"
install -m644 /tmp/promtail.service /etc/systemd/system/promtail.service
install -m644 /tmp/zz-campus-audit.sh /etc/profile.d/zz-campus-audit.sh
grep -q zz-campus-audit /etc/bash.bashrc || printf '\n# campus audit (2026-12-23)\n[ -r /etc/profile.d/zz-campus-audit.sh ] && . /etc/profile.d/zz-campus-audit.sh\n' >> /etc/bash.bashrc
systemctl daemon-reload
systemctl enable promtail >/dev/null 2>&1
systemctl restart promtail
sleep 5
echo "promtail: $(systemctl is-active promtail)"
journalctl -u promtail --since -20s --no-pager | grep -i -E "level=(error|warn)" | tail -3 || true
