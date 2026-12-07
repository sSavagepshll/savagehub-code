# Arquitetura — SavageHub

```
Interface (PySide6)  ->  HubApi (Python, app/core)  ->  pwsh Backend\hubcli.ps1  ->  WinRM -> Server / estações
        |                        |
   AlertService  ->  AlertEngine ->  Store (SQLite: data\central.db)
```
O CLI (`CLI\`, `Scripts\`, `Modules\`) é independente do app e usa o mesmo `config\hub.json`, o mesmo módulo núcleo e o mesmo log de auditoria.

## Camadas
| Camada | Pasta | Responsabilidade |
|---|---|---|
| Interface | `app\ui\` (+ `app\main.py`) | janelas, temas (Matrix/Escuro/Claro), bandeja, serviço de alertas |
| Núcleo Python | `app\core\` | `HubApi`, credenciais em memória, banco, motor de alertas, execução assíncrona |
| Modo demo | `app\dev\` | `FakeHubApi`, banco semeado e fallbacks — só usados com `--demo` |
| Backend | `Backend\` | ponte não-interativa: um comando por chamada, JSON na entrada/saída |
| Núcleo PowerShell | `Modules\SavageHub.Core.psm1` | config, credenciais, auditoria, `Test-HubHost`, UI de console do CLI |

## Protocolo da ponte (Python <-> PowerShell)
Chamada: `pwsh -NoProfile -ExecutionPolicy Bypass -File Backend\hubcli.ps1 -Command <cmd>`
- **stdin**: um objeto JSON UTF-8 `{"params": {...}, "credentials": {"servidor": {"user","password"}, "estacoes": {...}}, "operator": "DOMINIO\\usuario"}`. A senha nunca vai em argumento nem em arquivo.
- **stdout**: exatamente uma linha JSON `{"ok": bool, "data": ..., "error": null | {"code","message"}}`. Diagnóstico vai para stderr.
- Códigos de erro: `AUTH`, `UNREACHABLE`, `NO_CREDENTIAL`, `BAD_PARAMS`, `REMOTE`, `INTERNAL`. O exit code é 0 sempre que o JSON foi emitido.
- Comandos que alteram algo gravam auditoria (`Logs\audit-AAAAMM.log`) com o `operator`.

### Comandos
| Comando | Escopo | Resumo |
|---|---|---|
| `hosts.test` | – | ping + porta 5985 em paralelo (padrão: servidor e estações) |
| `server.health` | servidor | uptime, CPU, memória, discos, maiores processos |
| `services.status` | servidor | estado de cada serviço do config |
| `services.action` | servidor | `start`/`stop`/`restart` com ordenação (start na ordem do config; stop na inversa) |
| `logs.query` | servidor | eventos erro/aviso por log, lendo um log por vez; devolve `errors` por log |
| `sessions.list` / `.logoff` / `.message` | servidor | sessões RDP via API WTS (listar, deslogar, avisar); sessão 0 protegida |
| `inventory.collect` | estações | hardware, SO, rede, discos, Defender, hotfix, em paralelo; falha parcial = campo `null` |
| `stations.action` | estações | `restart`, `shutdown`, `message`, `gpupdate`, `spooler_restart` (texto passado como argumento, nunca montado em string de comando) |
| `wallpaper.apply` | estações | wallpaper em perfis online (HKU) e offline (NTUSER.DAT), em paralelo |
| `audit.read` | – | últimos registros de auditoria (datas ISO) |

## Núcleo Python (`app\core\`)
- `HubApi` — um método bloqueante por comando; valida parâmetros antes de chamar o backend; sem credencial no escopo levanta `NeedCredentials(scope)`; `AuthError` descarta a credencial.
- `CredentialStore` — só memória; `repr` nunca mostra a senha.
- `Backend` — executa o `pwsh`, aplica timeout (mata o processo) e converte erros em exceções.
- `AsyncRunner` — executa chamadas em `QThreadPool`; callbacks sempre na thread da interface.
- `Store` (SQLite, `data\central.db`) — inventário, métricas, incidentes (`open_incident` com dedupe por chave, `ack`, `resolve`, `purge`). Nunca guarda senhas.
- `AlertEngine.run_cycle()` — verificações de hosts, serviços, saúde do servidor; pula checks sem credencial; resolve incidentes quando normaliza. Chaves: `host:<nome>`, `service:<nome>`, `disk:<unidade>`, `cpu`, `mem`.
- `save_config_sections()` — grava só a seção `Alertas` do `hub.json`, valida limites e cria `hub.json.bak`.

## Interface (`app\ui\`)
Uma página por tela em `pages\`; toda chamada passa pelo `AsyncRunner` (nunca bloqueia a interface); `NeedCredentials` abre o diálogo de senha e repete a ação; `alert_service.py` roda o ciclo de alertas por `QTimer`, sem nunca pedir senha, e dispara notificações na bandeja. Tema centralizado em `theme.py` (tokens de cor + QSS); `matrix.py` desenha a chuva de caracteres da lateral.

## Configuração e dados
- `config\hub.json` — única fonte de configuração (lida pelo app, pelo backend e pelo CLI).
- `data\central.db` — estado do app. `Logs\` — auditoria. Ambos fora do Git.
- No `.exe`, a raiz do projeto é achada subindo a partir do executável até encontrar `config\hub.json`.
