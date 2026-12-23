#!/usr/bin/env python3
"""Campus audit → Telegram (2026-12-23).

Каждые 20 с собирает из Loki/Prometheus/БД панели события «кто, что, где, когда»
и шлёт подробные сообщения в лог-группу Telegram:
  ⌨️ команды в терминале (cmd-audit), 🔐 sudo, 👑 su, 🔑 SSH-входы, 🚫 неудачные входы,
  🗓 правка crontab, 📦 установка/удаление пакетов, ⏻ выключение/перезагрузка,
  🔴/🟢 машина офлайн/онлайн, ♻️ машина перезагрузилась, 🖱 действия в веб-панели.

Автоматика (входы ключом campus_bot с сервера — опросы панели) не уведомляется,
но остаётся в Loki/Grafana. События, пришедшие с опозданием (машина была без сети),
ловятся окном LOOKBACK и не дублируются (seen-set на диске).
"""
import hashlib, html, json, os, re, sqlite3, sys, time, urllib.parse, urllib.request
from datetime import datetime

LOKI = 'http://127.0.0.1:3100/loki/api/v1/query_range'
PROM = 'http://127.0.0.1:9091/api/v1/query'
WEBUI_DB = '/home/kamran/projects/campus-infra/data/webui/webui.db'
ENV_FILE = '/opt/tg-campus-bot/client1.env'
STATE = os.path.expanduser('~/.local/state/campus-audit/state.json')
INTERVAL = 20
LOOKBACK = 3 * 3600          # сек — догоняем события машин, бывших без сети
SEEN_TTL = 4 * 3600
SERVER_IP = '10.10.4.120'
AUTOMATION_KEY = 'SHA256:/dVB/WFx8tY7zzp26thn7tikpzfMhivaMyloRsqAGas'   # ~/.ssh/campus_bot
SKIP_PANEL_ACTIONS = {'volume_guard', 'heartbeat'}

HOSTS = {'campus-server': 'Сервер CentOS', 'client1': 'Nərimanov (client1)', 'cgtk': 'City Garden (cgtk)',
         'ubuntu': 'Simurq (ubuntu)', 'client2': 'Client2 (client2)', 'sbtk': 'Seabreeze (sbtk)', 'wctk': 'Ağ-Şəhər (wctk)',
         'bstk': 'Bayıl məktəb (bstk)', 'bptk': 'Bayıl preschool (bptk)', 'proxmox': 'Proxmox'}
IPS = {SERVER_IP: 'сервер', '127.0.0.1': 'локально', 'локально': 'локально'}

# (ключ, LogQL) — у клиентов journald (метка ident), у сервера файлы secure/messages
QUERIES = [
    ('cmd',  '{ident="cmd-audit"}'),
    ('cmd',  '{host="campus-server", job="secure"} |= "cmd-audit["'),
    ('sudo', '{ident="sudo"} |= "COMMAND="'),
    ('sudo', '{host="campus-server", job="secure"} |= "sudo" |= "COMMAND="'),
    ('su',   '{ident="su"} |~ "session opened|FAILED"'),
    ('su',   '{host="campus-server", job="secure"} |~ "su(\\\\[[0-9]+\\\\])?: .*(session opened|FAILED)"'),
    ('ssh',  '{ident="sshd"} |~ "Accepted |Failed password|Invalid user|authentication failure"'),
    ('ssh',  '{host="campus-server", job="secure"} |~ "sshd\\\\[[0-9]+\\\\]: (Accepted |Failed password|Invalid user)"'),
    ('cron', '{ident="crontab"} |~ "REPLACE|DELETE|BEGIN EDIT"'),
    ('cron', '{host="campus-server"} |~ "crontab\\\\[[0-9]+\\\\]: .*(REPLACE|DELETE|BEGIN EDIT)"'),
    ('pkg',  '{job="packages"} |~ "^(Commandline|Requested-By):"'),
    ('pkg',  '{filename="/var/log/dnf.rpm.log"} |~ "SUBDEBUG (Installed|Erase|Upgrade)"'),
    ('power', '{ident="systemd-logind"} |~ "System is (rebooting|powering down)|Power key pressed"'),
    ('power', '{host="campus-server"} |~ "systemd-logind.*(System is (rebooting|powering down)|Power key pressed)"'),
]


def log(*a):
    print(datetime.now().strftime('%F %T'), *a, flush=True)


def env():
    d = {}
    with open(ENV_FILE) as f:
        for line in f:
            if '=' in line and not line.lstrip().startswith('#'):
                k, v = line.split('=', 1)
                d[k.strip()] = v.strip().strip('"').strip("'")
    return d


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


def http_json(url, params, timeout=30):
    with urllib.request.urlopen(url + '?' + urllib.parse.urlencode(params), timeout=timeout) as r:
        return json.loads(r.read())


def e(s):
    return html.escape(str(s), quote=False)


def host_name(h):
    return HOSTS.get(h, h)


def ip_name(ip):
    return f'{ip} ({IPS[ip]})' if ip in IPS and ip != IPS[ip] else IPS.get(ip, ip)


def fmt_ts(ns):
    return datetime.fromtimestamp(int(ns) / 1e9).strftime('%d.%m %H:%M:%S')



# ── маскировка секретов: пароли/токены в командах не уходят в Telegram ──────
_REDACT = [
    (re.compile(r"(echo\s+)(['\"]?)[^|'\"]+\2(\s*\|\s*sudo\s+-S)"), r"\1\2••••\2\3"),
    (re.compile(r"(?i)((?:pass(?:word|wd)?|pwd|token|secret|api[_-]?key|auth)\s*[=:]\s*)(['\"]?)[^\s'\"]+\2"), r"\1\2••••\2"),
    (re.compile(r"(?i)(sshpass\s+-p\s*)(\S+)"), r"\1••••"),
    (re.compile(r"(?i)(mysql\S*\s+.*?-p)(\S+)"), r"\1••••"),
    (re.compile(r"(?i)(--password[= ])(\S+)"), r"\1••••"),
    (re.compile(r"(?i)(chpasswd|passwd\s+--stdin)(.*)"), r"\1 ••••"),
    (re.compile(r"\b(bot\d{6,}:)[A-Za-z0-9_-]{20,}"), r"\1••••"),
    (re.compile(r"(?i)(https?://[^:/\s]+:)[^@/\s]+@"), r"\1••••@"),
]


def redact(s):
    for rx, rep in _REDACT:
        s = rx.sub(rep, s)
    return s

# ── разбор строк ───────────────────────────────────────────────────────────
KV = re.compile(r'(\w+)=(.*?)(?= \w+=|$)')


def parse_cmd(line):
    m = line.split('cmd-audit', 1)[-1]
    m = m[m.find('user='):] if 'user=' in m else line
    head, _, cmd = m.partition(' cmd=')
    d = dict(KV.findall(head))
    rc = d.get('rc', '?')
    who = d.get('user', '?')
    real = d.get('real', who)
    whotxt = e(who) if real in ('', who) else f'{e(who)} (вошёл как {e(real)})'
    status = '✅' if rc == '0' else f'⚠️ код {e(rc)}'
    return (f'⌨️ <b>Команда</b> · 👤 {whotxt} · 🌐 {e(ip_name(d.get("from", "?")))}\n'
            f'📂 {e(d.get("pwd", "?"))} · {e(d.get("tty", ""))} · {status}\n<code>{e(cmd.strip())}</code>')


def parse_sudo(line):
    m = re.search(r'(?:sudo(?:\[\d+\])?:)?\s*(\S+)\s*:\s*((?:TTY|PWD|[\w ]*incorrect|[\w ]*NOT in sudoers).*)', line)
    if not m:
        return f'🔐 <b>sudo</b>\n<code>{e(line)}</code>'
    user, rest = m.groups()
    d = dict(re.findall(r'(\w+)=(.*?)(?= ; \w+=|$)', rest.replace(' ; ', ' ; ')))
    fail = 'incorrect password' in rest or 'NOT in sudoers' in rest
    return (f'{"🚫" if fail else "🔐"} <b>sudo{" — ОТКАЗ" if fail else ""}</b> · 👤 {e(user)} → {e(d.get("USER", "root"))}\n'
            f'📂 {e(d.get("PWD", "?"))} · {e(d.get("TTY", ""))}\n<code>{e(d.get("COMMAND", rest))}</code>')


def parse_ssh(line):
    m = re.search(r'Accepted (\S+) for (\S+) from (\S+) port \d+(?:.*?(SHA256:\S+))?', line)
    if m:
        method, user, ip, fp = m.groups()
        if ip == SERVER_IP and fp == AUTOMATION_KEY:
            return None                                   # опросы панели/автоматики — не шумим
        how = {'publickey': 'по ключу', 'password': 'по паролю'}.get(method, method)
        return f'🔑 <b>Вход по SSH</b> · 👤 {e(user)} · 🌐 {e(ip_name(ip))} · {e(how)}'
    m = re.search(r'(Failed password|Invalid user) (?:for )?(?:invalid user )?(\S+) from (\S+)', line)
    if m:
        kind, user, ip = m.groups()
        return f'🚫 <b>Неудачный вход SSH</b> · 👤 {e(user)} · 🌐 {e(ip_name(ip))} · {e(kind)}'
    if 'authentication failure' in line:
        return f'🚫 <b>Ошибка аутентификации</b>\n<code>{e(line[-200:])}</code>'
    return None


def parse_simple(kind, line):
    if kind == 'su':
        m = re.search(r'session opened for user (\S+?)(?:\(uid=\d+\))? by (\S+?)(?:\(uid=\d+\))?$', line)
        if m:
            return f'👑 <b>su</b> · 👤 {e(m.group(2))} → {e(m.group(1))}'
        return f'🚫 <b>su — отказ</b>\n<code>{e(line[-200:])}</code>'
    if kind == 'cron':
        m = re.search(r'\((\S+)\) (REPLACE|DELETE|BEGIN EDIT)', line)
        what = {'REPLACE': 'заменён', 'DELETE': 'удалён', 'BEGIN EDIT': 'открыт на редактирование'}
        if m:
            return f'🗓 <b>crontab {what.get(m.group(2), m.group(2))}</b> · 👤 {e(m.group(1))}'
        return f'🗓 <b>crontab</b>\n<code>{e(line[-200:])}</code>'
    if kind == 'pkg':
        if line.startswith('Commandline:'):
            c = line.split(':', 1)[1].strip()
            if 'unattended-upgrade' in c:
                return '📦 <b>Автообновление пакетов</b> (unattended-upgrades)'
            return f'📦 <b>Пакеты (apt)</b>\n<code>{e(c)}</code>'
        if line.startswith('Requested-By:'):
            return None                      # «кто» уже виден в sudo-событии рядом
        m = re.search(r'SUBDEBUG (Installed|Erase|Upgrade\w*): (\S+)', line)
        if m:
            return f'📦 <b>Пакет {e(m.group(1))}</b>: <code>{e(m.group(2))}</code>'
    if kind == 'power':
        if 'reboot' in line:
            return '⏻ <b>Перезагрузка машины запущена</b>'
        if 'powering down' in line:
            return '⏻ <b>Выключение машины запущено</b>'
        return '⏻ <b>Нажата кнопка питания</b>'
    return f'<code>{e(line[-300:])}</code>'


def render(kind, line):
    line = redact(line)
    if kind == 'cmd':
        return parse_cmd(line)
    if kind == 'sudo':
        return parse_sudo(line)
    if kind == 'ssh':
        return parse_ssh(line)
    return parse_simple(kind, line)


# ── источники ──────────────────────────────────────────────────────────────
def loki_events(now):
    out = []
    start = (now - LOOKBACK) * 10**9
    for kind, q in QUERIES:
        try:
            r = http_json(LOKI, {'query': q, 'start': start, 'end': now * 10**9, 'limit': 500, 'direction': 'forward'}, timeout=45)
        except Exception as ex:
            log('loki', kind, ex)
            continue
        for s in r.get('data', {}).get('result', []):
            host = s['stream'].get('host', '?')
            for ns, line in s['values']:
                key = hashlib.sha1(f'{host}|{ns}|{line}'.encode()).hexdigest()[:20]
                out.append((int(ns), host, kind, line, key))
    out.sort()
    return out


def prom_events(st):
    msgs = []
    try:
        up = {x['metric'].get('instance'): x['value'][1] for x in http_json(PROM, {'query': 'up{job="node"}'})['data']['result']}
        boot = {x['metric'].get('instance'): float(x['value'][1]) for x in http_json(PROM, {'query': 'node_boot_time_seconds'})['data']['result']}
    except Exception as ex:
        log('prom', ex)
        return msgs
    old_up, old_boot = st.get('up', {}), st.get('boot', {})
    for inst, v in up.items():
        if inst in old_up and old_up[inst] != v:
            msgs.append((inst, '🟢 <b>Машина снова онлайн</b>' if v == '1' else '🔴 <b>Машина ОФЛАЙН</b> — не отвечает'))
    for inst, b in boot.items():
        if inst in old_boot and abs(old_boot[inst] - b) > 60:
            msgs.append((inst, f'♻️ <b>Машина перезагрузилась</b> · запущена {datetime.fromtimestamp(b).strftime("%d.%m %H:%M:%S")}'))
    st['up'], st['boot'] = up, {**old_boot, **boot}
    return msgs


def panel_events(st):
    msgs = []
    try:
        con = sqlite3.connect(f'file:{WEBUI_DB}?mode=ro', uri=True, timeout=5)
        last = st.get('panel_id')
        if last is None:
            st['panel_id'] = con.execute('SELECT COALESCE(MAX(id),0) FROM activity_log').fetchone()[0]
            return msgs
        rows = con.execute('SELECT id, username, action, machine, detail, happened_at, ip FROM activity_log WHERE id > ? ORDER BY id LIMIT 200', (last,)).fetchall()
        con.close()
    except Exception as ex:
        log('panel', ex)
        return msgs
    for rid, user, action, machine, detail, at, ip in rows:
        st['panel_id'] = rid
        if action in SKIP_PANEL_ACTIONS or user == 'system':
            continue
        txt = (f'🖱 <b>Веб-панель</b> · 👤 {e(user)} · 🌐 {e(ip or "?")}\n'
               f'⚙️ {e(action)}' + (f' → {e(host_name(machine))}' if machine else '') +
               (f'\n📝 {e(str(detail)[:300])}' if detail else '') + f'\n🕐 {e(at)}')
        msgs.append(('panel', txt))
    return msgs


# ── Telegram ───────────────────────────────────────────────────────────────
def tg_send(token, chat, text):
    body = urllib.parse.urlencode({'chat_id': chat, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': 'true'}).encode()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(f'https://api.telegram.org/bot{token}/sendMessage', data=body, timeout=20) as r:
                return True
        except urllib.error.HTTPError as ex:
            if ex.code == 429:
                time.sleep(int(json.loads(ex.read() or b'{}').get('parameters', {}).get('retry_after', 5)) + 1)
                continue
            log('tg', ex.code, ex.read()[:200])
            return False
        except Exception as ex:
            log('tg', ex)
            time.sleep(3)
    return False


def chunks(header, items, limit=3800):
    cur = header
    for it in items:
        if len(cur) + len(it) + 2 > limit:
            yield cur
            cur = header
        cur += '\n\n' + it
    if cur != header:
        yield cur


def cycle(st, token, chat, first):
    now = int(time.time())
    seen = st.setdefault('seen', {})
    by_host = {}
    for ns, host, kind, line, key in loki_events(now):
        if key in seen:
            continue
        seen[key] = now
        if first:
            continue
        txt = render(kind, line)
        if txt:
            by_host.setdefault(host, []).append(f'{txt}\n🕐 {fmt_ts(ns)}')
    for host, txt in prom_events(st):
        if not first:
            by_host.setdefault(host, []).append(f'{txt}\n🕐 {datetime.now().strftime("%d.%m %H:%M:%S")}')
    panel = panel_events(st)
    for k in [k for k, t in seen.items() if now - t > SEEN_TTL]:
        del seen[k]
    sent = 0
    for host, items in by_host.items():
        for msg in chunks(f'🖥 <b>{e(host_name(host))}</b>', items):
            sent += tg_send(token, chat, msg)
    if panel:
        for msg in chunks('🌐 <b>Веб-панель Campus</b>', [t for _, t in panel]):
            sent += tg_send(token, chat, msg)
    return sent


def main():
    cfg = env()
    token, chat = cfg.get('BOT_TOKEN'), os.environ.get('AUDIT_CHAT_ID') or cfg.get('LOG_GROUP_ID')
    if not token or not chat:
        sys.exit('нет BOT_TOKEN / LOG_GROUP_ID в ' + ENV_FILE)
    st = load_state()
    first = not st.get('initialized')
    if '--test' in sys.argv:
        tg_send(token, chat, '✅ <b>Аудит Campus запущен</b>\nБуду сообщать: команды в терминале, sudo, su, входы SSH (и неудачные), '
                             'правки crontab, пакеты, выключение/перезагрузку, офлайн/онлайн машин, действия в веб-панели.')
        return
    log('start; first run' if first else 'start')
    while True:
        try:
            n = cycle(st, token, chat, first)
            if first:
                st['initialized'] = True
                first = False
                log('initialized (история не отправлялась)')
            elif n:
                log('sent', n)
            save_state(st)
        except Exception as ex:
            log('cycle error', repr(ex))
        time.sleep(INTERVAL)


if __name__ == '__main__':
    main()
