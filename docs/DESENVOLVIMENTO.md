# Desenvolvimento — SavageHub

## Ambiente
```powershell
cd C:\SavageHub
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt -r requirements.txt
```
Requisitos: Python 3.14, PowerShell 7 (`pwsh`). A pasta `.venv\` não vai ao Git.

## Executar
```powershell
.\.venv\Scripts\python -m app.main --demo   # dados simulados, sem rede
.\.venv\Scripts\python -m app.main          # modo real (pede senha quando preciso)
```

## Testes
```powershell
.\.venv\Scripts\python -m pytest tests -q
```
Cobrem protocolo da ponte (com um backend *stub* em `tests\stub_backend.py`), mapeamento de erros, credenciais, `AsyncRunner`, banco, motor de alertas, validação da API e gravação de configuração. Nenhum teste toca em servidor ou estações reais, e nenhum altera o `hub.json` real.
O backend PowerShell tem teste manual: `'{"params":{}}' | pwsh -NoProfile -File Backend\hubcli.ps1 -Command hosts.test` deve imprimir **uma única linha JSON**.

## Gerar o .exe
```powershell
tools\build_exe.bat
```
Gera `bin\SavageHub\SavageHub.exe` (pasta completa, ícone `app\assets\savagehub.ico`). A pasta `build\` temporária é apagada ao fim. Depois de compilar, **abra o .exe** (`--demo`) para confirmar — erro de importação só aparece em execução.

## Como adicionar uma funcionalidade
1. **Backend**: novo comando em `Backend\commands\` registrado no despachante de `hubcli.ps1` (emitir só o JSON final; ações que alteram algo chamam `Write-HubAudit`).
2. **Núcleo**: método em `HubApi` (escopo de credencial + validação de parâmetros) e teste em `tests\`.
3. **Interface**: página em `app\ui\pages\` ligada em `NAV` (`main_window.py`); use sempre o `AsyncRunner`; cubra a tela no `FakeHubApi` (`app\dev\`) para o modo demo.

## Armadilhas conhecidas
- **`Invoke-Command -ArgumentList`**: `(, $lista), $outro` aninha o array e quebra o comando remoto. Use `$lista, $outro`; para um único argumento-array use `(, $lista)`.
- **`QAbstractSpinBox.NoButtons`** faz o Qt/Windows desenhar o texto fora da área visível — não usar.
- **Captura de tela offscreen** (`QT_QPA_PLATFORM=offscreen`) no Windows desenha quadradinhos no lugar do texto; use a plataforma padrão para screenshots.
- **`ConvertFrom-Json`** converte textos de data em `DateTime` — use `-DateKind String` quando o formato importa (auditoria).
- **QSS**: o `QLineEdit` interno do `QSpinBox` herda borda/padding; veja a regra `QSpinBox QLineEdit` em `theme.py`.
- Git: se aparecer *dubious ownership*, rode `git config --global --add safe.directory C:/SavageHub`.
