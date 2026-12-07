# Histórico de versões

## 2.1.0 — SavageHub, aplicativo visual
- Novo aplicativo desktop (PySide6) com tema Matrix/Escuro/Claro e `.exe` (`bin\SavageHub\SavageHub.exe`).
- Telas: Painel (com tendências de 24 h), Alertas, Serviços, Logs, Estações (com ações remotas), Sessões RDP, Inventário, Wallpaper, Auditoria e Configurações.
- Alertas em segundo plano com incidentes, reconhecimento, histórico e notificações na bandeja do sistema.
- Banco local (`data\central.db`) para incidentes, métricas e inventário.
- Ponte PowerShell (`Backend\`) com protocolo JSON; 75 testes automatizados.
- Serviço `ErpDbAccess` corrigido (nome sem espaço). Consulta de logs passa a ler um log por vez e mostrar o erro real de cada um.
- Documentação reorganizada (`README.md`, `docs\`).
- Interface responsiva: tamanho mínimo 720x480, menu lateral que vira só ícones em janelas estreitas, páginas com rolagem, barras de controles que quebram linha, cartões e gráficos que reorganizam colunas; lembra tamanho/posição da janela e funciona com escala do Windows de 100% a 200%.

## 2.0.0 — CLI profissional
- Configuração central em `config\hub.json` (máquinas, serviços, executáveis, logs).
- Núcleo compartilhado (`Modules\SavageHub.Core.psm1`): credencial única por sessão, auditoria em `Logs\`, seleção múltipla (`1,3`, `2-5`, `todos`), confirmações em ações destrutivas.
- Serviços unificados (status/iniciar/parar/reiniciar) com ordem correta de parada; wallpaper em paralelo pulando máquinas offline; diagnóstico de rede; saúde do servidor; monitor com alerta por mudança de estado.
- Correção do `StopServices` e do `if` vazio do wallpaper presentes na v1.

## 1.x — Beta
- Menu em console com scripts independentes: monitoramento de serviços, logs, PS Remoting, wallpaper, start/stop de serviços e executáveis.
