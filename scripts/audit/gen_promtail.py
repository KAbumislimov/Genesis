import sys
host, user, url = sys.argv[1:4]
print(f"""# Promtail — {host}. Единый конфиг campus (2026-12-23). Шлёт в Loki на сервере.
# Источники: journald (ssh, sudo, cron, команды пользователей [cmd-audit], systemd, ядро),
# action.log (звонки/плеер), журнал пакетов apt/dpkg. Позиции — на диске (переживают перезагрузку).
server:
  http_listen_port: 9080
  grpc_listen_port: 0
positions:
  filename: /var/lib/promtail/positions.yaml
clients:
  - url: {url}
    backoff_config:
      min_period: 1s
      max_period: 1m
      max_retries: 100000
scrape_configs:
  - job_name: journal
    journal:
      max_age: 1h
      labels:
        job: journal
        host: {host}
    relabel_configs:
      - source_labels: ['__journal__systemd_unit']
        target_label: unit
      - source_labels: ['__journal_priority_keyword']
        target_label: level
      - source_labels: ['__journal_syslog_identifier']
        target_label: ident
  - job_name: campus_action
    static_configs:
      - targets: [localhost]
        labels:
          job: campus_action
          host: {host}
          __path__: /home/{user}/action.log
  - job_name: packages
    static_configs:
      - targets: [localhost]
        labels:
          job: packages
          host: {host}
          __path__: /var/log/apt/history.log
""")
