<img src="app/assets/savagehub_256.png" alt="Ícone do Savage Hub" width="96">

# Savage Hub — Central de Administração de TI

![PowerShell](https://img.shields.io/badge/PowerShell-7-5391FE?logo=powershell&logoColor=white)
![Python](https://img.shields.io/badge/Python-PySide6-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-WinRM-0078D6)

Aplicativo de administração de TI para um servidor Windows e suas estações: monitoramento e alertas, serviços, logs, sessões RDP, inventário, verificações de segurança, ações remotas e padronização das máquinas.

> **Versão de portfólio.** Nomes de empresa, servidor, estações, usuários e serviços são fictícios. As capturas abaixo foram geradas no modo de demonstração, com dados simulados.

![Painel](docs/img/painel.png)

## O problema
Sem ferramentas pagas de monitoramento remoto, acompanhar serviços de um ERP e dar suporte a várias estações é um trabalho manual e reativo.

## A solução
Duas interfaces sobre os mesmos scripts PowerShell (WinRM):

- **Aplicativo desktop** (Python/PySide6), com temas Matrix, escuro e claro.
- **CLI** com menu no terminal.

| Segurança | Serviços |
|---|---|
| ![Segurança](docs/img/seguranca.png) | ![Serviços](docs/img/servicos.png) |
| **Estações** | **Inventário** |
| ![Estações](docs/img/estacoes.png) | ![Inventário](docs/img/inventario.png) |

## Experimente sem rede
```powershell
pip install -r requirements.txt
python -m app.main --demo
```
O modo `--demo` usa dados simulados e não toca em nenhuma máquina.

## Uso real
Requer Windows com PowerShell 7 e WinRM (TCP 5985) habilitado no servidor e nas estações. Ajuste `config/hub.json` com os seus nomes de máquinas e serviços.

## Cuidados de segurança
- Senhas ficam só na memória da sessão, nunca em disco.
- Ações que alteram produção exigem digitar `CONFIRMAR`.
- Ações relevantes são registradas em log de auditoria.
- Restrinja o `TrustedHosts` do WinRM às suas máquinas, em vez de `*`.

## Testes
```powershell
pip install -r requirements-dev.txt
pytest
```

## Documentação
[Uso](docs/USO.md) · [Arquitetura](docs/ARQUITETURA.md) · [Desenvolvimento](docs/DESENVOLVIMENTO.md) · [Histórico de versões](CHANGELOG.md)

**Autor:** Guilherme dos Anjos Luz


## Ferramentas de IA

Projeto de Guilherme dos Anjos Luz, desenvolvido com apoio de Claude, Google Gemini e Antigravity.
