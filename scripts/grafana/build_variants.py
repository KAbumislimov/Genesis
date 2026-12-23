"""Генератор 6 вариантов дашборда Campus для Grafana (2026-12-23)."""
import json, base64, urllib.request

PW = [l.split('=', 1)[1].strip() for l in open('/home/kamran/projects/campus-infra/.env') if l.startswith('GRAFANA_PASSWORD=')][0]
H = {'Authorization': 'Basic ' + base64.b64encode(f'admin:{PW}'.encode()).decode(), 'Content-Type': 'application/json'}
G = 'http://127.0.0.1:3000'

def api(method, path, body=None):
    req = urllib.request.Request(G + path, data=json.dumps(body).encode() if body is not None else None, headers=H, method=method)
    try:
        return json.loads(urllib.request.urlopen(req, timeout=20).read() or b'{}')
    except urllib.error.HTTPError as e:
        return {'error': e.code, 'body': e.read().decode()[:300]}

PROM = {'type': 'prometheus', 'uid': 'prometheus'}
LOKI = {'type': 'loki', 'uid': 'loki'}

UP = 'up{job="node"}'
CPU = '100 - avg by (instance)(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100'
RAM = '100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)'
DISK = '100 * (1 - node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"})'
TEMP = 'max by (instance)(node_hwmon_temp_celsius)'
UPTIME = 'time() - node_boot_time_seconds'
NET_RX = 'sum by (instance)(rate(node_network_receive_bytes_total{device!~"lo|docker.*|veth.*|br.*|tailscale.*"}[5m]))'
NET_TX = 'sum by (instance)(rate(node_network_transmit_bytes_total{device!~"lo|docker.*|veth.*|br.*|tailscale.*"}[5m]))'
LOAD = 'node_load5'

NOISE = r' !~ "pam_unix\\(sshd:session\\)|systemd-logind|session-[0-9]+\\.scope|Accepted publickey|Started [Ss]ession|Disconnected from user|Received disconnect|Removed session|New session|logged out"'
ERR = r' |~ "(?i)(error|failed|exception|critical|fatal|ошибка|xəta)"'
ALL_LOGS = '{host=~".+"}' + NOISE

_id = [0]
def nid():
    _id[0] += 1
    return _id[0]

def pt(expr, legend='{{instance}}', instant=False, ref='A'):
    t = {'datasource': PROM, 'expr': expr, 'legendFormat': legend, 'refId': ref}
    if instant:
        t['instant'] = True; t['range'] = False
    return t

def lt(expr, ref='A', legend=None, qtype='range'):
    t = {'datasource': LOKI, 'expr': expr, 'refId': ref, 'queryType': qtype}
    if legend:
        t['legendFormat'] = legend
    return t

def thr(*steps):
    """steps: (value|None, color)"""
    return {'mode': 'absolute', 'steps': [{'value': v, 'color': c} for v, c in steps]}

def panel(ptype, title, x, y, w, h, targets, ds=PROM, **kw):
    p = {'id': nid(), 'type': ptype, 'title': title, 'gridPos': {'x': x, 'y': y, 'w': w, 'h': h},
         'datasource': ds, 'targets': targets}
    p.update(kw)
    return p

def row(title, y, collapsed=False):
    return {'id': nid(), 'type': 'row', 'title': title, 'gridPos': {'x': 0, 'y': y, 'w': 24, 'h': 1}, 'collapsed': collapsed, 'panels': []}

def text(content, x, y, w, h, title=''):
    return {'id': nid(), 'type': 'text', 'title': title, 'gridPos': {'x': x, 'y': y, 'w': w, 'h': h},
            'options': {'mode': 'html', 'content': content}, 'transparent': True}

UP_MAP = [{'type': 'value', 'options': {'1': {'text': 'ОНЛАЙН', 'color': 'green', 'index': 0},
                                         '0': {'text': 'ОФЛАЙН', 'color': 'red', 'index': 1}}}]

def stat(title, x, y, w, h, targets, unit='none', th=None, color_mode='background', graph='none', text_mode='auto',
         mappings=None, decimals=None, orient='auto', ds=PROM, justify='center', calcs='lastNotNull', **kw):
    d = {'unit': unit, 'thresholds': th or thr((None, 'green')), 'color': {'mode': 'thresholds'}}
    if mappings: d['mappings'] = mappings
    if decimals is not None: d['decimals'] = decimals
    return panel('stat', title, x, y, w, h, targets, ds=ds, fieldConfig={'defaults': d, 'overrides': []},
                 options={'colorMode': color_mode, 'graphMode': graph, 'textMode': text_mode, 'justifyMode': justify,
                          'orientation': orient, 'reduceOptions': {'calcs': [calcs], 'fields': '', 'values': False},
                          'wideLayout': True, 'showPercentChange': False}, **kw)

def gauge(title, x, y, w, h, targets, unit='percent', mn=0, mx=100, th=None, **kw):
    return panel('gauge', title, x, y, w, h, targets,
                 fieldConfig={'defaults': {'unit': unit, 'min': mn, 'max': mx, 'decimals': 0,
                                           'thresholds': th or thr((None, 'green'), (70, 'orange'), (90, 'red')),
                                           'color': {'mode': 'thresholds'}}, 'overrides': []},
                 options={'showThresholdLabels': False, 'showThresholdMarkers': True, 'minVizHeight': 75, 'sizing': 'auto',
                          'reduceOptions': {'calcs': ['lastNotNull'], 'fields': '', 'values': False}}, **kw)

def bargauge(title, x, y, w, h, targets, unit='percent', mn=0, mx=100, mode='lcd', th=None, orient='horizontal', color=None, **kw):
    d = {'unit': unit, 'min': mn, 'max': mx, 'decimals': 0, 'thresholds': th or thr((None, 'green'), (70, 'orange'), (90, 'red')),
         'color': color or {'mode': 'thresholds'}}
    return panel('bargauge', title, x, y, w, h, targets, fieldConfig={'defaults': d, 'overrides': []},
                 options={'displayMode': mode, 'orientation': orient, 'showUnfilled': True, 'valueMode': 'color', 'namePlacement': 'left',
                          'sizing': 'auto', 'minVizHeight': 16, 'maxVizHeight': 40,
                          'reduceOptions': {'calcs': ['lastNotNull'], 'fields': '', 'values': False}}, **kw)

def ts(title, x, y, w, h, targets, unit='percent', fill=25, gradient='opacity', color=None, draw='line', stack=False,
       ds=PROM, line=2, interp='smooth', legend='list', mn=None, mx=None, th=None, th_style='off', bar_align=0, **kw):
    custom = {'drawStyle': draw, 'lineWidth': line, 'fillOpacity': fill, 'gradientMode': gradient, 'lineInterpolation': interp,
              'showPoints': 'never', 'spanNulls': True, 'barAlignment': bar_align,
              'stacking': {'mode': 'normal' if stack else 'none', 'group': 'A'}, 'thresholdsStyle': {'mode': th_style},
              'axisBorderShow': False, 'axisPlacement': 'auto'}
    d = {'unit': unit, 'custom': custom, 'color': color or {'mode': 'palette-classic'}, 'thresholds': th or thr((None, 'green'))}
    if mn is not None: d['min'] = mn
    if mx is not None: d['max'] = mx
    return panel('timeseries', title, x, y, w, h, targets, ds=ds, fieldConfig={'defaults': d, 'overrides': []},
                 options={'legend': {'displayMode': legend, 'placement': 'bottom', 'showLegend': legend != 'hidden', 'calcs': []},
                          'tooltip': {'mode': 'multi', 'sort': 'desc'}}, **kw)

def logs(title, x, y, w, h, expr, wrap=True, order='Descending', **kw):
    return panel('logs', title, x, y, w, h, [lt(expr)], ds=LOKI,
                 options={'showTime': True, 'showLabels': False, 'showCommonLabels': False, 'wrapLogMessage': wrap,
                          'prettifyLogMessage': False, 'enableLogDetails': True, 'dedupStrategy': 'exact', 'sortOrder': order}, **kw)

def state_tl(title, x, y, w, h, targets, kind='state-timeline', **kw):
    opts = {'showValue': 'never', 'alignValue': 'center', 'rowHeight': 0.85, 'mergeValues': True,
            'legend': {'showLegend': False, 'displayMode': 'list', 'placement': 'bottom'}, 'tooltip': {'mode': 'single'}}
    if kind == 'status-history':
        opts = {'showValue': 'never', 'rowHeight': 0.9, 'colWidth': 0.95,
                'legend': {'showLegend': False, 'displayMode': 'list', 'placement': 'bottom'}, 'tooltip': {'mode': 'single'}}
    return panel(kind, title, x, y, w, h, targets,
                 fieldConfig={'defaults': {'mappings': UP_MAP, 'thresholds': thr((None, 'red'), (1, 'green')),
                                           'color': {'mode': 'thresholds'}, 'custom': {'fillOpacity': 85, 'lineWidth': 0}}, 'overrides': []},
                 options=opts, **kw)

def table(title, x, y, w, h, targets, overrides=None, transformations=None, ds=PROM, **kw):
    return panel('table', title, x, y, w, h, targets, ds=ds,
                 fieldConfig={'defaults': {'custom': {'align': 'center', 'cellOptions': {'type': 'auto'}}, 'thresholds': thr((None, 'green'))},
                              'overrides': overrides or []},
                 options={'showHeader': True, 'cellHeight': 'md', 'footer': {'show': False}}, transformations=transformations or [], **kw)

def dash(uid, title, panels, tags, desc, time_from='now-24h', templating=None, style='dark', refresh='30s', links=None):
    return {'uid': uid, 'title': title, 'tags': ['campus', 'вариант'] + tags, 'timezone': 'browser', 'editable': True,
            'graphTooltip': 1, 'time': {'from': time_from, 'to': 'now'}, 'refresh': refresh, 'schemaVersion': 39,
            'description': desc, 'panels': panels, 'templating': {'list': templating or []}, 'style': style,
            'links': links or [], 'fiscalYearStartMonth': 0, 'liveNow': False}

HOST_VAR = {'name': 'host', 'label': 'Машина (онлайн)', 'type': 'query', 'datasource': PROM,
            'query': {'query': 'query_result(up{job="node"} == 1)', 'refId': 'H'}, 'regex': '/instance="([^"]+)"/',
            'definition': 'query_result(up{job="node"} == 1)', 'refresh': 2, 'multi': True, 'includeAll': True,
            'current': {'selected': True, 'text': ['All'], 'value': ['$__all']}, 'sort': 1}
SEARCH_VAR = {'name': 'search', 'label': '🔎 Поиск в логах', 'type': 'textbox', 'query': '', 'current': {'text': '', 'value': ''}}

def header(title, sub, emoji, grad):
    return text(f'''<div style="display:flex;align-items:center;gap:18px;padding:10px 18px;border-radius:14px;background:{grad};
box-shadow:0 8px 30px rgba(0,0,0,.35)"><div style="font-size:38px">{emoji}</div><div><div style="font-size:24px;font-weight:700;color:#fff;letter-spacing:.02em">{title}</div>
<div style="font-size:13px;color:rgba(255,255,255,.8)">{sub}</div></div></div>''', 0, 0, 24, 3)

# ═════════════ 1. ЦЕНТР УПРАВЛЕНИЯ (NOC) ═════════════
def v1():
    _id[0] = 0; P = []
    P.append(header('Центр управления кампусами', 'Все машины на одном экране · обновление каждые 30 с', '🛰️', 'linear-gradient(90deg,#0f2027,#203a43,#2c5364)'))
    P.append(stat('Онлайн', 0, 3, 4, 4, [pt('sum(up{job="node"})', 'онлайн', True)], th=thr((None, 'green')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Офлайн', 4, 3, 4, 4, [pt('count(up{job="node"} == 0) or vector(0)', 'офлайн', True)], th=thr((None, 'green'), (1, 'red')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Активные тревоги', 8, 3, 4, 4, [pt('count(ALERTS{alertstate="firing"}) or vector(0)', 'тревоги', True)], th=thr((None, 'green'), (1, 'orange'), (3, 'red')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Ошибок в логах (1 ч)', 12, 3, 6, 4, [lt('sum(count_over_time(' + ALL_LOGS + ERR + ' [1h]))', qtype='instant')], ds=LOKI,
                  th=thr((None, 'green'), (20, 'orange'), (100, 'red')), color_mode='background_solid', graph='area', text_mode='value'))
    P.append(stat('Самая горячая машина', 18, 3, 6, 4, [pt('max(' + TEMP + ')', 'макс', True)], unit='celsius', decimals=0,
                  th=thr((None, 'green'), (65, 'orange'), (80, 'red')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Машины', 0, 7, 24, 4, [pt(UP, '{{instance}}', True)], mappings=UP_MAP, th=thr((None, 'red'), (1, 'green')),
                  color_mode='background', text_mode='value_and_name', orient='vertical'))
    P.append(state_tl('Доступность за сутки', 0, 11, 24, 7, [pt(UP)]))
    P.append(bargauge('CPU', 0, 18, 6, 8, [pt(CPU)]))
    P.append(bargauge('Память', 6, 18, 6, 8, [pt(RAM)]))
    P.append(bargauge('Диск /', 12, 18, 6, 8, [pt(DISK)], th=thr((None, 'green'), (80, 'orange'), (92, 'red'))))
    P.append(bargauge('Температура', 18, 18, 6, 8, [pt(TEMP)], unit='celsius', mx=100, th=thr((None, 'blue'), (45, 'green'), (65, 'orange'), (80, 'red'))))
    return dash('campus-v1-noc', '① Центр управления', P, ['noc'], 'Большие плитки статуса, полоса доступности, LCD-индикаторы нагрузки.')

# ═════════════ 2. НЕОН ═════════════
def v2():
    _id[0] = 0; P = []
    P.append(header('Campus · Neon', 'Графики с неоновым свечением', '🌌', 'linear-gradient(90deg,#41295a,#2F0743)'))
    sch = lambda s: {'mode': s, 'fixedColor': 'purple'}
    P.append(ts('CPU, %', 0, 3, 12, 9, [pt(CPU)], fill=35, gradient='hue', color=sch('continuous-BlPu'), line=3, mn=0, mx=100))
    P.append(ts('Память, %', 12, 3, 12, 9, [pt(RAM)], fill=35, gradient='hue', color=sch('continuous-GrYlRd'), line=3, mn=0, mx=100))
    P.append(ts('Температура, °C', 0, 12, 12, 9, [pt(TEMP)], unit='celsius', fill=30, gradient='scheme', color=sch('continuous-RdYlGr'), line=3,
                th=thr((None, 'transparent'), (80, 'red')), th_style='line+area'))
    P.append(ts('Сеть ↓ / ↑', 12, 12, 12, 9, [pt(NET_RX, '↓ {{instance}}'), pt('-' + NET_TX, '↑ {{instance}}', ref='B')], unit='Bps', fill=20, gradient='opacity', line=2))
    for i, (t, q, u, mx, th_) in enumerate([('CPU', CPU, 'percent', 100, None), ('RAM', RAM, 'percent', 100, None),
                                          ('Диск', DISK, 'percent', 100, thr((None, 'green'), (80, 'orange'), (92, 'red'))),
                                          ('Темп.', TEMP, 'celsius', 100, thr((None, 'blue'), (45, 'green'), (65, 'orange'), (80, 'red')))]):
        P.append(gauge(t, i * 6, 21, 6, 7, [pt(q)], unit=u, mx=mx, th=th_))
    return dash('campus-v2-neon', '② Неон — графики', P, ['neon'], 'Плавные градиентные графики CPU/RAM/температуры/сети и круговые индикаторы.')

# ═════════════ 3. КАРТОЧКИ КАМПУСОВ ═════════════
def v3():
    _id[0] = 0; P = []
    P.append(header('Карточки кампусов', 'Каждая машина — своя карточка: статус, нагрузка, свежие логи · выбери машины сверху', '🏫', 'linear-gradient(90deg,#134E5E,#71B280)'))
    r = row('🖥️  $host', 3); r['repeat'] = 'host'; P.append(r)
    sel = '{instance="$host"}'
    P.append(stat('Статус', 0, 4, 3, 5, [pt('up{job="node",instance="$host"}', '', True)], mappings=UP_MAP, th=thr((None, 'red'), (1, 'green')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Работает', 3, 4, 3, 5, [pt('time() - node_boot_time_seconds' + sel, '', True)], unit='s', decimals=0, th=thr((None, 'blue')), color_mode='value', text_mode='value'))
    P.append(gauge('CPU', 6, 4, 3, 5, [pt('100 - avg(rate(node_cpu_seconds_total{mode="idle",instance="$host"}[5m])) * 100', '')]))
    P.append(gauge('RAM', 9, 4, 3, 5, [pt('100 * (1 - node_memory_MemAvailable_bytes' + sel + ' / node_memory_MemTotal_bytes' + sel + ')', '')]))
    P.append(gauge('Диск', 12, 4, 3, 5, [pt('100 * (1 - node_filesystem_avail_bytes{mountpoint="/",instance="$host"} / node_filesystem_size_bytes{mountpoint="/",instance="$host"})', '')],
                   th=thr((None, 'green'), (80, 'orange'), (92, 'red'))))
    P.append(gauge('Темп.', 15, 4, 3, 5, [pt('max(node_hwmon_temp_celsius' + sel + ')', '')], unit='celsius', th=thr((None, 'blue'), (45, 'green'), (65, 'orange'), (80, 'red'))))
    P.append(logs('Свежие события (без SSH-шума)', 18, 4, 6, 5, '{host="$host"}' + NOISE, wrap=False))
    return dash('campus-v3-cards', '③ Карточки кампусов', P, ['cards'], 'По карточке на каждую машину (повтор по переменной «Машина»).', templating=[HOST_VAR])

# ═════════════ 4. ЛОГИ — АНАЛИТИКА ═════════════
def v4():
    _id[0] = 0; P = []
    P.append(header('Логи — аналитика', 'Сколько пишут машины, где ошибки, поиск по тексту (поле сверху) · SSH-шум скрыт', '📊', 'linear-gradient(90deg,#1e3c72,#2a5298)'))
    q = '{host=~".+"}' + NOISE + ' |~ "(?i)$search"'
    P.append(ts('Поток логов по машинам', 0, 3, 16, 8, [lt('sum by (host) (count_over_time(' + q + ' [$__interval]))', legend='{{host}}')], ds=LOKI,
                unit='short', draw='bars', fill=80, gradient='opacity', stack=True, interp='linear', line=1))
    P.append(panel('piechart', 'Доля логов по источникам (24 ч)', 16, 3, 8, 8, [lt('sum by (job) (count_over_time(' + q + ' [24h]))', legend='{{job}}', qtype='instant')], ds=LOKI,
                   fieldConfig={'defaults': {'color': {'mode': 'palette-classic'}, 'unit': 'short'}, 'overrides': []},
                   options={'pieType': 'donut', 'displayLabels': ['percent'], 'legend': {'displayMode': 'table', 'placement': 'right', 'showLegend': True, 'values': ['value']},
                            'reduceOptions': {'calcs': ['lastNotNull'], 'fields': '', 'values': False}, 'tooltip': {'mode': 'single'}}))
    P.append(ts('Ошибки во времени', 0, 11, 16, 7, [lt('sum by (host) (count_over_time(' + q + ERR + ' [$__interval]))', legend='{{host}}')], ds=LOKI,
                unit='short', draw='bars', fill=90, color={'mode': 'continuous-YlRd'}, stack=True, interp='linear', line=1))
    P.append(bargauge('Ошибок за период по машинам', 16, 11, 8, 7, [lt('sum by (host) (count_over_time(' + q + ERR + ' [$__range]))', legend='{{host}}', qtype='instant')],
                      ds=LOKI, unit='short', mn=0, mx=None, mode='gradient', th=thr((None, 'green'), (10, 'orange'), (100, 'red'))))
    P.append(logs('Только ошибки', 0, 18, 12, 10, q + ERR))
    P.append(logs('Все события', 12, 18, 12, 10, q))
    return dash('campus-v4-logs', '④ Логи — аналитика', P, ['logs'], 'Гистограммы потока логов и ошибок, доли источников, поиск.', templating=[SEARCH_VAR])

# ═════════════ 5. ЗВОНКИ И ПЛЕЕР ═════════════
def v5():
    _id[0] = 0; P = []
    P.append(header('Звонки и плеер', 'Что и когда звенело · Simurq action.log + cron на машинах', '🔔', 'linear-gradient(90deg,#f12711,#f5af19)'))
    act = '{host="ubuntu",job="campus_action"}'
    P.append(stat('Звонков сегодня (Simurq)', 0, 3, 6, 5, [lt('sum(count_over_time(' + act + ' |= "OK" [24h]))', qtype='instant')], ds=LOKI,
                  th=thr((None, 'orange')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Сбоев (24 ч)', 6, 3, 6, 5, [lt('sum(count_over_time(' + act + ' |~ "(?i)(fail|❌|xəta|ошибка|error)" [24h])) or vector(0)', qtype='instant')], ds=LOKI,
                  th=thr((None, 'green'), (1, 'red')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Запусков cron (24 ч, client1)', 12, 3, 6, 5, [lt('sum(count_over_time({host="client1",unit="cron.service"} |= "CMD" [24h]))', qtype='instant')], ds=LOKI,
                  th=thr((None, 'blue')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Последний звонок', 18, 3, 6, 5, [lt('sum(count_over_time(' + act + ' [7d]))', qtype='instant')], ds=LOKI,
                  th=thr((None, 'purple')), color_mode='background_solid', text_mode='value'))
    P[-1]['title'] = 'Записей за неделю'
    P.append(ts('Звонки по часам', 0, 8, 24, 7, [lt('sum(count_over_time(' + act + ' |= "OK" [1h]))', legend='звонков')], ds=LOKI,
                unit='short', draw='bars', fill=85, color={'mode': 'fixed', 'fixedColor': 'orange'}, interp='linear', legend='hidden'))
    P.append(logs('Журнал звонков Simurq', 0, 15, 14, 12, act))
    P.append(logs('Cron на машинах', 14, 15, 10, 12, '{host=~"client1|ubuntu|cgtk"} |~ "CRON|cron" |~ "CMD"', wrap=False))
    return dash('campus-v5-bells', '⑤ Звонки и плеер', P, ['bells'], 'Счётчики звонков и сбоев, звонки по часам, журнал звонков и cron.', time_from='now-2d')

# ═════════════ 6. МИНИМАЛ — ДОСТУПНОСТЬ ═════════════
def v6():
    _id[0] = 0; P = []
    P.append(text('<div style="font-size:26px;font-weight:300;color:#d8d9da;padding:6px 4px">Доступность <b style="color:#73bf69">кампусов</b> <span style="font-size:14px;color:#8e8e8e">· 7 дней</span></div>', 0, 0, 24, 2))
    P.append(state_tl('История по часам', 0, 2, 24, 9, [pt('max_over_time(up{job="node"}[1h])')], kind='status-history', interval='1h'))
    P.append(bargauge('Доступность за 7 дней', 0, 11, 12, 9, [pt('avg_over_time(up{job="node"}[7d]) * 100', '{{instance}}', True)],
                      mode='basic', th=thr((None, 'red'), (90, 'orange'), (99, 'green'))))
    P.append(bargauge('Работает без перезагрузки', 12, 11, 12, 9, [pt('(time() - node_boot_time_seconds) / 86400', '{{instance}}', True)],
                      unit='d', mx=60, mode='basic', th=thr((None, 'orange'), (1, 'blue'))))
    P.append(panel('alertlist', 'Тревоги', 0, 20, 24, 6, [], ds=None,
                   options={'viewMode': 'list', 'groupMode': 'default', 'groupBy': [], 'maxItems': 20, 'sortOrder': 1, 'dashboardAlerts': False,
                            'alertName': '', 'alertInstanceLabelFilter': '', 'stateFilter': {'firing': True, 'pending': True, 'noData': False, 'normal': False, 'error': True},
                            'showInstances': True, 'datasource': 'Prometheus'}))
    return dash('campus-v6-minimal', '⑥ Минимал — доступность', P, ['minimal'], 'Спокойный вид: история доступности, проценты за неделю, аптайм, тревоги.', time_from='now-7d', refresh='1m')

# ═════════════ 7. АУДИТ — КТО ЧТО ДЕЛАЛ ═════════════
def v7():
    _id[0] = 0; P = []
    P.append(header('Аудит — кто, что, где, когда', 'Команды в терминале, sudo, входы SSH, crontab, пакеты · по всем машинам · те же события уходят в Telegram', '🕵️', 'linear-gradient(90deg,#232526,#414345)'))
    CMD = '{ident="cmd-audit", host=~"$ahost"}'
    SUDO = '{ident="sudo", host=~"$ahost"} |= "COMMAND="'
    SSH = '{ident="sshd", host=~"$ahost"} |~ "Accepted |Failed password|Invalid user" !~ "SHA256:/dVB/WFx8tY7zzp26thn7tikpzfMhivaMyloRsqAGas"'
    SRV = '{host="campus-server", job="secure"} |~ "cmd-audit\\\\[|COMMAND=|sshd\\\\[[0-9]+\\\\]: (Accepted|Failed)" !~ "SHA256:/dVB/WFx8tY7zzp26thn7tikpzfMhivaMyloRsqAGas"'
    P.append(stat('Команд', 0, 3, 6, 4, [lt('sum(count_over_time(' + CMD + ' [$__range])) or vector(0)', qtype='instant')], ds=LOKI, th=thr((None, 'blue')), color_mode='background_solid', graph='area', text_mode='value'))
    P.append(stat('sudo', 6, 3, 6, 4, [lt('sum(count_over_time(' + SUDO + ' [$__range])) or vector(0)', qtype='instant')], ds=LOKI, th=thr((None, 'purple')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Входов SSH (люди)', 12, 3, 6, 4, [lt('sum(count_over_time(' + SSH + ' |= "Accepted" [$__range])) or vector(0)', qtype='instant')], ds=LOKI, th=thr((None, 'green')), color_mode='background_solid', text_mode='value'))
    P.append(stat('Неудачных входов', 18, 3, 6, 4, [lt('sum(count_over_time({ident="sshd", host=~"$ahost"} |~ "Failed password|Invalid user" [$__range])) or vector(0)', qtype='instant')], ds=LOKI, th=thr((None, 'green'), (1, 'orange'), (10, 'red')), color_mode='background_solid', text_mode='value'))
    P.append(ts('Активность по машинам', 0, 7, 24, 6, [lt('sum by (host) (count_over_time(' + CMD + ' [$__interval]))', legend='команды {{host}}'),
                                                    lt('sum by (host) (count_over_time(' + SUDO + ' [$__interval]))', ref='B', legend='sudo {{host}}')], ds=LOKI,
                unit='short', draw='bars', fill=85, stack=True, interp='linear', line=1))
    P.append(logs('⌨️ Команды в терминале (кто · откуда · папка · код · команда)', 0, 13, 24, 10, CMD))
    P.append(logs('🔐 sudo', 0, 23, 12, 9, SUDO))
    P.append(logs('🔑 Входы SSH (без автоматики панели)', 12, 23, 12, 9, SSH))
    P.append(logs('🖥 Сервер CentOS — команды, sudo, входы', 0, 32, 12, 8, SRV))
    P.append(logs('🗓 crontab и 📦 пакеты', 12, 32, 12, 8, '{host=~"$ahost"} |~ "REPLACE|DELETE|BEGIN EDIT|^Commandline:|SUBDEBUG (Installed|Erase)"'))
    AH = {'name': 'ahost', 'label': 'Машина', 'type': 'custom', 'query': 'campus-server,client1,cgtk,ubuntu', 'multi': True, 'includeAll': True,
          'allValue': '.+', 'current': {'selected': True, 'text': ['All'], 'value': ['$__all']},
          'options': []}
    return dash('campus-v7-audit', '⑦ Аудит — кто что делал', P, ['audit'], 'Все действия людей на машинах: команды, sudo, входы, crontab, пакеты.', time_from='now-24h', templating=[AH])

if __name__ == '__main__':
    folder = api('POST', '/api/folders', {'title': 'Campus — варианты', 'uid': 'campus-variants'})
    print('folder', folder.get('uid') or folder)
    for f in (v1, v2, v3, v4, v5, v6, v7):
        d = f()
        r = api('POST', '/api/dashboards/db', {'dashboard': d, 'folderUid': 'campus-variants', 'overwrite': True, 'message': 'вариант 2026-12-23'})
        print(d['title'], r.get('status'), r.get('url') or r)
