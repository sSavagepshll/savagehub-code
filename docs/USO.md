# Manual de uso — SavageHub

## Primeiros passos
1. Abra o atalho `SavageHub (App).lnk` (ou `bin\SavageHub\SavageHub.exe`). A janela se chama *SavageHub | Central de Controles de TI - Empresa Exemplo*.
2. Ao usar a primeira função que acessa o servidor, o app pede a senha do administrador (uma vez por sessão; os escopos *servidor* e *estações* são independentes). Se a senha for recusada, ela é descartada e pedida de novo.
3. O botão no rodapé do menu alterna o tema: **Matrix** (padrão), **Escuro** e **Claro**. A escolha fica salva.
4. Fechar a janela **minimiza para a bandeja** do Windows para continuar vigiando; para encerrar de verdade use *Sair* no menu do ícone da bandeja.

Use `bin\SavageHub\SavageHub.exe --demo` para treinar sem tocar na rede.

## Telas
| Tela | Para que serve |
|---|---|
| **Painel** | Visão geral: serviços rodando/parados, máquinas online/offline, faixa de incidentes abertos, gráficos de 24 h (CPU, memória, disco) e saúde do servidor. Atualiza sozinho (intervalo configurável). |
| **Alertas** | Incidentes detectados pela verificação automática: abertos, reconhecidos e histórico. *Reconhecer* marca que alguém está cuidando; incidentes se fecham sozinhos quando a condição normaliza. *Verificar agora* força uma checagem. |
| **Serviços** | Estado dos serviços do servidor; iniciar, parar e reiniciar com seleção múltipla. Parar/reiniciar exigem `CONFIRMAR`. A parada segue a ordem inversa da de início. |
| **Logs** | Erros e avisos do Windows e do RDP no servidor, por janela de horas, com filtro por texto/nível, detalhe da mensagem e exportação CSV. |
| **Estações** | Ping e WinRM de todas as máquinas; abrir PS Remoting numa janela nova; ações remotas: reiniciar e desligar (com atraso e `CONFIRMAR`), enviar mensagem, `gpupdate /force`, reiniciar spooler. |
| **Sessões RDP** | Usuários conectados ao servidor: enviar aviso ou deslogar (com `CONFIRMAR`; a sessão 0 é protegida). |
| **Inventário** | Modelo, série, CPU, RAM, SO, último boot, IP/MAC, usuário, discos, Defender e último hotfix de cada estação; filtro, detalhe, exportação CSV. Máquinas offline mostram os últimos dados conhecidos e a data em que foram vistas. |
| **Wallpaper** | Aplica o wallpaper padrão (online e offline) nas estações escolhidas, em paralelo, com resultado por estação. |
| **Auditoria** | Histórico de tudo que foi feito pelo app e pelo CLI. |
| **Configurações** | Limites dos alertas (disco, CPU, memória), intervalo e notificações. Salvar pede `CONFIRMAR` e guarda uma cópia `hub.json.bak`. |

## Como os alertas funcionam
A cada `Alertas.IntervaloMinutos` (padrão 5) o app verifica, **sem pedir senha** (verificações sem credencial são puladas e a tela Alertas avisa):

| Condição | Gravidade | Chave do incidente |
|---|---|---|
| Servidor sem resposta | crítico | `host:<servidor>` |
| Estação offline (só se `AlertarEstacoesOffline` = true) | aviso | `host:<estação>` |
| Serviço monitorado parado ou inexistente | crítico | `service:<nome>` |
| Disco ≥ limite de aviso / crítico | aviso / crítico | `disk:<unidade>` |
| CPU ou memória acima do limite por N ciclos seguidos | aviso | `cpu` / `mem` |

Incidentes novos geram notificação na bandeja (se `Notificar` = true). Dados mais antigos que 90 dias são limpos automaticamente.
**Dica:** informe a senha do servidor logo ao abrir e deixe o app aberto/minimizado para a vigilância funcionar.

## Animações

- **Abertura:** ao iniciar, uma sequência estilo terminal (chuva Matrix, verificações reais do SERVER e das estações e o logo em 3D) dura cerca de 4 s. Esc, Enter, Espaço ou um clique pulam a abertura.
- **Painel:** os cartões se inclinam em 3D sob o mouse e viram quando o número muda (a borda pisca quando a situação piora). Os gráficos se redesenham a cada atualização, e o radar da rede mostra o SERVER no centro e as estações em volta: verde online, vermelho piscando offline. Passe o mouse num ponto para ver o nome.
- **Configurações → Aparência → Animações:** *Completo* ou *Reduzido* (sem abertura longa, sem 3D, radar mais lento). É uma preferência deste computador e vale na hora. Em acesso remoto (RDP), o padrão já é *Reduzido*.
- Para desligar tudo, defina a variável de ambiente SAVAGEHUB_NO_ANIM=1.
- Com a janela minimizada ou na bandeja, as animações ficam pausadas e não gastam CPU.

## CLI (menu no terminal)
Abra pelo `SavageHub.lnk`. Opções: monitor contínuo de serviços (nova janela), saúde do servidor, diagnóstico de rede, serviços (status/iniciar/parar/reiniciar), executar appservers (.exe), logs, acesso remoto, wallpaper, auditoria, esquecer credenciais, ajuda.
Em listas, escolha vários itens com vírgulas e faixas: `1,3` · `2-5` · `todos`.

## Problemas comuns
| Sintoma | Causa provável |
|---|---|
| "Credencial recusada" | usuário/senha incorretos (o app pede de novo) |
| "Não foi possível conectar… WinRM" | máquina desligada ou WinRM/porta 5985 fechados (veja *Estações*) |
| Serviço aparece "NãoEncontrado" | nome diferente do real em `config\hub.json` (o nome é o do serviço, ex.: `ErpDbAccess`, sem espaço) |
| Alertas "verificação parcial" | falta informar a senha do servidor |
| Antivírus bloqueou o `.exe` | libere `bin\SavageHub\` na lista de exceções |
