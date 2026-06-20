# Multi Input Sync

Multi Input Sync é uma aplicação Python 3.12 para controlar vários computadores Windows na mesma rede local usando um único teclado e mouse. Um computador atua como servidor, captura eventos globais de entrada e replica esses eventos via TCP para dois ou mais clientes, que reproduzem as ações usando a API nativa do Windows `SendInput`.

## Como Funciona

O servidor usa hooks globais do `pynput` para capturar movimento do mouse, cliques, scroll e eventos de teclado mesmo quando o terminal não está em foco. Cada evento é normalizado, serializado como JSON por linha e enviado para todos os clientes conectados.

Cada cliente mantém uma conexão TCP com o servidor, lê mensagens linha a linha, valida o JSON recebido e injeta o evento no Windows com `ctypes` e `SendInput`. Se a conexão cair, o cliente aguarda alguns segundos e tenta reconectar automaticamente.

## Arquitetura

- `shared/`: modelo de eventos, serialização JSONL e configuração de logs.
- `server/`: configuração, captura global e servidor TCP com broadcast.
- `client/`: cliente TCP e injetor Windows.
- `config/config.json`: configuração padrão editável.
- `tests/`: testes de eventos, protocolo e configuração.
- `main_server.py`: entrada do servidor.
- `main_client.py`: entrada do cliente.

## Requisitos

- Python 3.12.
- Windows 10 ou Windows 11 nos clientes.
- Todos os computadores na mesma LAN.
- Mesma resolução, mesmo fator de escala do Windows e mesmo layout de monitores.
- Mesmo layout de teclado para melhores resultados.

## Instalação

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Se `python` não estiver disponível no terminal, instale o Python 3.12 ou ajuste o PATH antes de executar os comandos.

## Configuração

Edite `config/config.json` conforme o IP do servidor:

```json
{
  "server": {
    "host": "0.0.0.0",
    "port": 5050,
    "client_queue_size": 1000,
    "heartbeat_interval_seconds": 5
  },
  "client": {
    "server_host": "127.0.0.1",
    "server_port": 5050,
    "reconnect_interval_seconds": 3,
    "socket_timeout_seconds": 15
  },
  "capture": {
    "enabled_keyboard": true,
    "enabled_mouse": true
  }
}
```

Nos clientes, altere `client.server_host` para o IP LAN do servidor.

## Como Rodar

Com interface gráfica:

```powershell
python launcher.py
```

Na janela, escolha `Iniciar como Servidor` no computador principal ou `Iniciar como Cliente` nos computadores que receberão os eventos. No modo cliente, informe o IP LAN do servidor antes de iniciar.

No computador principal:

```powershell
python main_server.py
```

Em cada cliente:

```powershell
python main_client.py
```

Use `Ctrl+C` para encerrar servidor ou cliente. Este MVP não implementa hotkey global de emergência.

## Gerar Executável

Instale uma versão real do Python 3.12 no Windows antes de empacotar. O stub da Microsoft Store em `WindowsApps\python.exe` não funciona para build.

Para gerar o executável com PyInstaller:

```powershell
.\build_exe.ps1
```

O resultado será:

```text
dist/
  MultiInputSync.exe
  config/config.json
  logs/.gitkeep
```

Execute `dist\MultiInputSync.exe`. O arquivo `dist\config\config.json` pode ser editado depois do build para mudar porta, IP padrão do servidor e intervalos.

## Protocolo TCP

O protocolo usa JSON por linha. Como TCP é stream-based, cada mensagem termina com `\n`, permitindo que o cliente leia eventos com segurança linha a linha.

Exemplo:

```json
{"timestamp":1718794523.123,"type":"mouse_move","x":1250,"y":540,"screen_width":1920,"screen_height":1080}
```

Tipos de evento:

- `mouse_move`
- `mouse_down`
- `mouse_up`
- `mouse_wheel`
- `key_down`
- `key_up`
- `heartbeat`
- `connect`
- `disconnect`

Eventos de teclado incluem `key` e, quando disponível, `vk`. Eventos de movimento do mouse incluem `x`, `y` e dimensões da tela do servidor quando disponíveis.

## Concorrência e Latência

O servidor usa `threading`. Cada cliente possui uma fila de envio e uma thread escritora própria, então um socket lento não bloqueia diretamente os outros clientes. Se a fila de um cliente ficar cheia, o evento mais antigo é descartado antes de inserir o novo evento.

Essa política mantém baixa latência, mas pode perder eventos importantes como `key_up` ou `mouse_up`, deixando uma tecla ou botão preso no cliente. Uma versão futura deve substituir isso por coalescing por tipo ou desconexão do cliente lento.

## Logs

Logs são emitidos no console e gravados em:

- `logs/server.log`
- `logs/client.log`

Os logs incluem timestamp, nível e origem do módulo.

## Testes

```powershell
pytest
```

Os testes automatizados cobrem serialização, desserialização, validação de eventos, JSON inválido e carregamento de configuração. Captura global, LAN real e `SendInput` exigem testes manuais em máquinas Windows.

## Limitações Conhecidas

- Foco inicial em Windows 10 e Windows 11.
- Não há autenticação, criptografia ou descoberta automática de clientes.
- O servidor não injeta eventos localmente.
- A injeção assume mesma resolução, escala e layout de monitores.
- Layouts de teclado diferentes podem produzir caracteres diferentes.
- Múltiplos monitores são documentados, mas não normalizados de forma avançada.
- Eventos descartados por fila cheia podem deixar teclas ou botões presos.
- Hooks globais podem exigir permissões adequadas dependendo da política do Windows.

## Cuidados de Segurança

Use apenas em rede local confiável. Qualquer cliente conectado ao servidor receberá e reproduzirá entradas de teclado e mouse. Não exponha a porta TCP à internet. Em versões futuras, adicione autenticação, criptografia e lista de clientes autorizados.

## Roadmap

- Aprimorar interface gráfica.
- Autenticação entre servidor e cliente.
- Criptografia.
- Descoberta automática de clientes na LAN.
- Configuração visual.
- Suporte a Linux e macOS.
- Sincronização avançada entre monitores.
- Compressão ou protocolo binário.
- Métricas de latência.
