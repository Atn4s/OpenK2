# OpenK2 — MotoSpeed K2 no Linux (e no Windows)

[English](README.md) · **Português**

Configurador não oficial do **MotoSpeed Gaming Keyboard K2**, o keypad RGB de 2 teclas para osu!
(USB `04d9:a2d0`). A MotoSpeed só oferece app para Windows, então no Linux não havia como remapear as
teclas nem mudar a iluminação. Este projeto resolve isso, e também roda no Windows.

![captura do openk2-gui](docs/screenshot.png)

- **Interface gráfica** (`openk2-gui`) com prévia animada da luz, em português, inglês e espanhol
- **Macros e combinações com Ctrl/Shift/Alt**, com um editor de macro que grava o que você digita
- **Linha de comando** (`openk2`) para scripts e dotfiles
- **Sem dependências**: só a biblioteca padrão do Python 3 (Tkinter na GUI). Acessa o teclado via
  `hidraw` no Linux e `hid.dll` no Windows
- **Sem serviço rodando**: a configuração fica gravada no próprio teclado, pode fechar o app depois de aplicar

> [!NOTE]
> ### 🤖 Feito por engenharia reversa, feita por uma IA
> O protocolo USB foi obtido por **engenharia reversa feita pelo [Claude](https://claude.com/claude-code)**
> (modelo de IA da Anthropic, usado pelo Claude Code), por **análise estática** do app oficial para Windows
> (`MotoSpeed Gaming Keyboard K2.exe`, 2021: `MouseDriver.exe` + `hiddll.dll`). O Claude desmontou as
> funções que montam cada pacote USB (luz, teclas, macros, cores), descobriu o formato dos bytes e
> escreveu este código. O dono do projeto só queria usar o teclado no Linux, e não existia nada pronto.
>
> Cada pacote bate, byte a byte, com o que o app oficial enviaria (veja [PROTOCOLO.md](PROTOCOLO.md) e os
> testes). A única diferença proposital é opcional: brilho abaixo de 255 nos modos em que o firmware não
> tem ajuste de brilho (veja [Iluminação](#iluminação)). Nenhum código ou binário da MotoSpeed está
> incluído neste repositório.

> [!WARNING]
> **Os testes em hardware ainda são poucos.** Os pacotes foram conferidos com o app desmontado, não com
> uma captura USB. Se algo não funcionar no seu teclado, [abra uma issue](#problemas) com a saída do
> diagnóstico.

## O que funciona

| Função | App oficial | OpenK2 |
|---|---|---|
| Remapear as 2 teclas (teclado, mouse, multimídia) | ✅ | ✅ |
| Iluminação: 6 modos, velocidade, 8 cores | ✅ | ✅ |
| 6 modos de luz extras que existem no protocolo | escondidos | ✅ (experimental) |
| Brilho nos modos estático / respiração | slider aparece, mas **não é enviado** | ✅ (escurece as cores) |
| Seletor de cor com paleta e R/G/B | ✅ | ✅ (+ campo hex) |
| Macros (até 2, gravadas no teclado), gravadas a partir do teclado | ✅ | ✅ |
| Ctrl/Shift/Alt junto da tecla | o app mostra, mas **não envia** ao teclado | ✅ (enviado como macro) |
| Sistema | Windows | Linux, Windows (experimental) |

## Instalação

### 1. Baixar

```bash
git clone https://github.com/Atn4s/OpenK2.git
cd openk2
python3 openk2_gui.py      # interface gráfica
python3 openk2.py info     # CLI: confere se o teclado foi detectado
```

Ou instale os comandos `openk2` e `openk2-gui` com o [pipx](https://pipx.pypa.io/):

```bash
pipx install .
```

O Tkinter faz parte do Python, mas algumas distros separam o pacote:
`sudo apt install python3-tk` (Debian/Ubuntu), `sudo dnf install python3-tkinter` (Fedora),
`sudo pacman -S tk` (Arch).

### 2. Permissão para usar sem sudo (Linux, uma vez só)

Por padrão, o Linux só deixa o root falar com o teclado. Uma regra udev libera o acesso para o seu
usuário, e só precisa ser instalada uma vez:

- **Interface gráfica:** se o teclado estiver conectado mas sem acesso, o OpenK2 abre uma janela que
  **mostra exatamente os comandos** que vai executar e pede a senha de administrador (via `pkexec`).
  Também dá para copiar os comandos e rodar você mesmo.
- **Linha de comando:** `openk2 install-udev` mostra os mesmos comandos e pergunta antes de executar.
- **Manualmente:**

  ```bash
  sudo cp 70-motospeed-k2.rules /etc/udev/rules.d/
  sudo udevadm control --reload-rules && sudo udevadm trigger
  ```

Se continuar dizendo "sem permissão", desconecte e reconecte o K2.

### Windows (experimental)

Instale o [Python 3](https://www.python.org/downloads/) (já vem com Tkinter), baixe o projeto e rode
`py openk2_gui.py` (ou `pipx install .` para ter os comandos `openk2` / `openk2-gui`). Não precisa de
driver nem do passo do udev: o OpenK2 fala com o teclado pelo `hid.dll`, do mesmo jeito que o app
oficial. Feche o app oficial da MotoSpeed antes, para um não sobrescrever o outro.
O backend do Windows (`openk2_win.py`) ainda não foi testado em hardware real, então relatos são bem-vindos.

## Uso

### Interface gráfica

- **Aba Teclas:** clique numa das duas teclas da prévia e escolha uma tecla, botão do mouse ou função
  multimídia. Digite uma combinação como `ctrl+c` e clique em **Usar nesta tecla**, ou abra o
  **Editor de macro** (veja [Combinações e macros](#combinações-e-macros)).
- **Aba Iluminação:** escolha o efeito e ajuste velocidade e brilho. Só aparecem os controles que
  valem para o modo escolhido. Para trocar uma cor, clique numa das 8 caixas e escolha a cor na paleta
  (matiz × saturação, com a barra de brilho embaixo) ou digite R/G/B ou o código hex.
- Clique em **Aplicar no teclado** para enviar tudo. O seletor de idioma fica no topo (🌐).

As configurações ficam em `~/.config/openk2/` (`%APPDATA%\openk2\` no Windows): `config.json` para o
teclado e `gui.json` para o idioma.

### Linha de comando

```bash
openk2 keys z x                          # tecla 1 = Z, tecla 2 = X
openk2 keys mouse_left mouse_right
openk2 keys ctrl+c ctrl+v                # combinações com Ctrl/Shift/Alt/Win
openk2 macro 1 "ctrl+c 50ms ctrl+v"      # tecla 1 = uma macro
openk2 macro 2 "+shift a b -shift" --repeat hold
openk2 light --mode static --color 00aaff --brightness 128
openk2 light --mode wave --brightness 200 --length 8
openk2 light --mode cycle_breathing --speed 4 --colors ff0000 00ff00 0000ff
openk2 list-keys                         # todos os nomes aceitos
openk2 show                              # configuração salva
openk2 apply                             # reenvia a configuração salva
openk2 reset                             # volta ao padrão (Z/X, estático)
openk2 -n light --mode neon              # -n = só mostra os pacotes, não envia
openk2 --lang en info                    # mensagens em pt / en / es (padrão: pelo $LANG)
```

(Use `python3 openk2.py …` se não instalou.) Igual ao app oficial, todo comando envia a configuração
**completa** (luz + teclas + macros + cores).

### Combinações e macros

A tabela de teclas do teclado não tem campo para modificadores, então uma combinação como `ctrl+c` é
gravada como uma pequena **macro**: aperta Ctrl, aperta C, solta C, solta Ctrl. O firmware guarda no
máximo **2** macros, o que basta para as duas teclas.

**Editor de macro.** Funciona como o do app oficial:

![editor de macro](docs/macro-editor.png)

- Clique em **● Gravar**, digite no teclado e clique em **■ Parar**. Segurar uma tecla vira um único
  apertar e soltar, e o que ainda estiver apertado ao parar é solto automaticamente.
- A espera usada na gravação pode ser **igual à digitação**, **fixa** ou **mínima (2 ms)**.
- Na lista de eventos dá para reordenar (▲ ▼), excluir, mudar a espera dos eventos selecionados ou
  inserir teclas e botões do mouse à mão (toque, só apertar, só soltar).
- Dê um nome à macro (aparece na tecla da prévia) e escolha o modo de repetição.
- As teclas são gravadas pela posição física, então layouts como o ABNT2 (`ç`) funcionam.

**Sintaxe em texto** (CLI, campo rápido da interface e `config.json`): passos separados por espaço.

| Passo | Significado |
|---|---|
| `a`, `f5`, `mouse_left` | toca uma tecla (aperta + solta) |
| `ctrl+c`, `ctrl+shift+esc`, `win+d` | toca uma combinação (aperta na ordem, solta na ordem inversa) |
| `+shift` / `-shift` | só aperta / só solta |
| `50ms` | espera depois do passo anterior (padrão 10 ms, máx. 2540 ms) |

Nomes dos modificadores: `ctrl`, `shift`, `alt`, `win` (ou `lctrl`, `rshift`, `ralt`, `altgr`, `rmeta`…).
Botões do mouse também funcionam: `mouse_left/right/middle/back/forward`, `scroll_up/down`.
Uma macro cabe em 62 bytes (uns 15 toques de tecla). Toda tecla apertada precisa ser solta.

**Modo de repetição** (`--repeat`): `count` toca a macro `--loops` vezes (1..255, padrão 1),
`toggle` liga/desliga a cada aperto, `hold` repete enquanto a tecla estiver apertada.

No `config.json` uma tecla pode ser um nome (`"z"`), uma combinação (`"ctrl+c"`) ou uma macro:
`{"macro": "ctrl+c 50ms ctrl+v", "repeat": "count", "loops": 1, "name": "Copiar e colar"}`.

> [!NOTE]
> O formato dos bytes da macro foi tirado do app oficial, mas ainda não foi testado no teclado.
> Em especial, esperas acima de 254 ms usam uma codificação estranha no app oficial, então esperas
> longas podem não sair exatas. Conte como ficou no seu teclado.

### Iluminação

**Modos:** `off, static, breathing, cycle_breathing, neon, wave`, mais os extras
`trail, trail_bounce, slide, yoyo, pinball, shooting_star`.

O app oficial só mostra os seis primeiros. Os extras existem no protocolo, mas ficam escondidos no
app oficial, então podem não funcionar no K2; a interface lista eles separados.

Como cada ajuste chega ao teclado:
- **velocidade**: 1..5 na respiração e nos modos extras; 1..10 em `neon` e `wave`, guardada em
  `--length` (o app oficial chama esse controle de "Frequência");
- **brilho**: o firmware só recebe em `neon` e `wave`. Nos outros modos o OpenK2 escurece as cores
  enviadas (em 255 os bytes são idênticos aos do app oficial);
- `static` e `breathing` usam só a **cor 1**; os modos cíclicos usam as 8.

## Problemas

Mande a saída de:

```bash
python3 openk2.py info
for d in /sys/class/hidraw/hidraw*; do echo $d; grep HID_ID $d/device/uevent; xxd $d/device/report_descriptor | head; done
```

No Windows, basta `py openk2.py info`.

O que ainda precisa ser confirmado em mais unidades:
- se as 2 teclas físicas são os slots 0 e 1 do firmware;
- se as cores saem certas (sem vermelho e azul trocados);
- macros e combinações, principalmente esperas acima de 254 ms;
- o brilho no estático / respiração (cores escurecidas);
- se os modos de luz extras fazem alguma coisa;
- o backend do Windows.

## Desenvolvimento

```bash
python3 -m unittest -v test_openk2
```

| Arquivo | Conteúdo |
|---|---|
| `openk2.py` | protocolo, montagem dos pacotes, macros, acesso ao hidraw, CLI |
| `openk2_win.py` | backend do Windows (`hid.dll` via ctypes) |
| `openk2_gui.py` | interface Tkinter: prévia, paleta de cores, editor de macro |
| `openk2_i18n.py` | traduções (pt, en, es). Para um idioma novo, basta adicionar um bloco em `STRINGS` |
| `test_openk2.py` | testes dos bytes dos pacotes e das macros, do mapeamento de teclas e das traduções |
| `PROTOCOL.md` / `PROTOCOLO.md` | o protocolo USB obtido por engenharia reversa (inglês / português) |
| `70-motospeed-k2.rules` | regra udev |

Contribuições são bem-vindas, principalmente relatos em hardware de macros, do Windows e de outras
revisões do K2.

## Aviso

Projeto independente, sem relação com a MotoSpeed. "MotoSpeed" e "K2" são usados só para identificar o
hardware compatível. O protocolo foi obtido por engenharia reversa para fins de interoperabilidade.
Use por sua conta e risco.

## Licença

[MIT](LICENSE)
