# Campus audit (2026-12-23): каждая команда интерактивной оболочки → системный журнал
# (тег cmd-audit). Оттуда — в Loki/Grafana и уведомление в Telegram (кто/откуда/где/что).
if [ -n "${BASH_VERSION:-}" ] && [ -n "${PS1:-}" ] && [ -z "${__CA_LOADED:-}" ]; then
  __CA_LOADED=1
  __ca_from="${SSH_CLIENT%% *}"; [ -z "$__ca_from" ] && __ca_from="локально"
  __ca_real="${SUDO_USER:-$(logname 2>/dev/null)}"; [ -z "$__ca_real" ] && __ca_real="$(id -un)"
  __ca_first=1
  __campus_audit() {
    local __rc=$? __c
    __c="$(HISTTIMEFORMAT= history 1 2>/dev/null | sed 's/^ *[0-9]* *//')"
    # первый вызов — до первой команды: в истории ещё старая строка из ~/.bash_history, не логируем
    if [ -n "${__ca_first:-}" ]; then __ca_first=; __ca_last="$__c"; return $__rc; fi
    if [ -n "$__c" ] && [ "$__c" != "$__ca_last" ]; then
      __ca_last="$__c"
      logger -t cmd-audit -p authpriv.notice -- "user=$(id -un) real=$__ca_real from=$__ca_from tty=$(tty 2>/dev/null | sed 's#/dev/##') pwd=$PWD rc=$__rc cmd=$__c"
    fi
    return $__rc
  }
  case ";${PROMPT_COMMAND:-};" in *__campus_audit*) ;; *) PROMPT_COMMAND="__campus_audit${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;; esac
fi
