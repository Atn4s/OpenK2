# Protocolo USB do MotoSpeed K2

[English](PROTOCOL.md)

Obtido por engenharia reversa feita pelo Claude (Anthropic), por análise estática do app oficial
(instalador Inno Setup 5.5.7, `MouseDriver.exe` + `hiddll.dll`). Os endereços de função são do `MouseDriver.exe`.
O app é um **driver de mouse genérico chinês reaproveitado** (strings "DPI", "Gun", "Sensor=3050"),
por isso o protocolo carrega campos de mouse que o K2 ignora.

## Dispositivo

- `Data.ini`: `VID=04D9`, `PID=A2D0` (Holtek), `Sensor=3050`.
- `hiddll.dll` abre **duas** coleções HID (`HidP_GetCaps`):
  - **comando**: `UsagePage 0xFF01, Usage 0x01` → `SetHIDFeature`
  - **dados**: `UsagePage 0xFF00, Usage 0x01` → `SetHIDFeature_1`
- Tudo é enviado com `HidD_SetFeature` (Feature Report). No Linux: `ioctl(HIDIOCSFEATURE)` no hidraw.
- Após cada envio bem sucedido o app espera 20 ms. Ao conectar o teclado, espera 500 ms antes de abrir.

| Canal | Report ID | Tamanho |
|---|---|---|
| comando | `0x02` | 8 bytes |
| dados | `0x05` | 65 bytes (1 + 64) |

## Sequência (ao conectar e ao clicar em Aplicar)

1. Luz — `0x04`
2. Teclas — `0x30` + dados (e macros `0x32`/`0x33` + dados)
3. DPI/cores — `0x31` + dados

## `02 04` — luz (função em `0x418790`)

```
02 04 RR DD MM P1 P2 00
RR = 4 - índice_polling (perfil de fábrica: 4)
DD = índice_DPI + 1 (fábrica: 1)
MM = modo 0..11: off, respiração, respiração cíclica, neon, onda, estático,
     rastro, rastro vai-e-volta, deslizar, yo-yo, bolinha, estrela cadente
se MM ∈ {3,4}: P1 = comprimento (1..10), P2 = brilho (0..255)
senão:         P1 = 6 - velocidade (velocidade 1..5), P2 = 0xFF
```

O que a página de luz do app oficial mostra (função em `0x40F390`): desligado: nada; respiração /
respiração cíclica: `frequency_slider` (1..5 → velocidade) + cores; neon / onda: `brightness_slider` +
`length_slider`, que tem o rótulo **"Frequência" (lento…rápido)**, ou seja, o "comprimento" é na
verdade a velocidade desses dois modos; estático: `brightness_slider` + cor, mas o estático continua
enviando `P2 = FF`, então esse slider não faz nada. Os modos 6..11 estão com `visible="false"` no skin
e provavelmente não existem no K2. O OpenK2 aplica o brilho fora de neon/onda escalando o RGB do
pacote `0x31`.

## `02 30` + dados — teclas (função em `0x418280`)

Dados (64 bytes): 16 slots × `[código, tipo]`, depois 16 × uint16 LE da tabela consumer fixa
`B5 B6 B7 CD E2 E9 EA 183 18A 192 194 221 223 224 227 22A`.

| tipo | código |
|---|---|
| `00` | HID usage de teclado (`04`=A … `E7`=RGUI); `F0` esq., `F1` dir., `F2` meio, `F3` voltar, `F4` avançar; `E8`/`E9` scroll ↑/↓, `EA`/`EB` tilt; `00` desligado |
| `02` | índice na tabela consumer (multimídia) |
| `03` | especial: `03` DPI+, `04` DPI-, `05`, `09`, `0A` troca modo de luz … |
| `04`/`14` | macro 1 / macro 2 (código = modo de repetição) |

Modificadores (Ctrl/Shift/Alt/Win) ficam salvos no perfil mas **não são enviados**.

## `02 32` / `02 33` + dados: macros (mesma função, `0x418280`)

O firmware guarda no máximo 2 macros. O app conta na ordem dos slots: o 1º slot de macro vira
`[repetição, 04]` e vai com `02 32`, o 2º vira `[repetição, 14]` e vai com `02 33`. Repetição:
`00` N vezes, `01` aperta liga/desliga, `02` enquanto segura. Cada um é seguido de um pacote de dados
com 64 bytes:

```
LL LL  eventos…  preenchido com 00
LL LL = número de loops, uint16 big-endian (UI: 1..255; só vale no modo 00)
```

Eventos de tecla (`apertar` = tipo 1, `soltar` = tipo 2 no app; código = HID usage do teclado
`04..E7`, mouse `F0` esq., `F1` dir., `F2` meio, `F3` voltar, `F4` avançar, `F8`/`F9` scroll):

| espera depois do evento | bytes |
|---|---|
| ≤ 254 ms | `D0 CC` com `D0 = (espera >> 1) \| 01` (apertar) ou `\| 81` (soltar) |
| > 254 ms | `D0 CC 00 01 HH LL` com `metade = espera >> 1`, `HHLL = metade` (big-endian), `D0 = (espera - metade + 5) / 10`, `\| 80` ao soltar |

O bit 7 do primeiro byte marca "soltar" e os 7 bits de baixo são a espera em unidades de 2 ms
("Min Delay (2MS)" no app). A forma longa é reproduzida como o app monta; o que o firmware faz com ela
não foi confirmado. Movimento de mouse (`D0 FA X Y`) também existe, mas o OpenK2 não usa. O app monta
até 128 bytes mas envia só os 64 primeiros, então o OpenK2 recusa macros com mais de 62 bytes de eventos.

Combinações com modificador: o diálogo "tecla do teclado" do app guarda o resultado com tipo interno
`0x79`, que não tem entrada na tabela de conversão (`0x4211E0`), então o slot sai como `00 00`
(desativado). O formato do slot não tem espaço para modificador; o OpenK2 envia combinações como macros.

## `02 31` + dados — DPI e cores (função em `0x418870`)

Base de 64 bytes = 4 linhas da seção `[ATTRIBUTE]` do `Data.ini`, com sobrescrita:

| bytes dos dados | conteúdo |
|---|---|
| 0..7 | intocados (`0a 0a 19 19 19 19 0f 02`) |
| 8..15 | 8 níveis de DPI codificados (sensor 3050: 1..8 direto, 9..12 → `0x45..0x48`, desabilitado → `|0x80`) |
| 16..39 | 8 cores da luz, RGB |
| 40..63 | 8 cores dos níveis de DPI, RGB |

## Pendências (precisa do hardware)

- Confirmar que as teclas físicas são os slots 0 e 1.
- Confirmar a ordem RGB das cores no LED.
- Ler os relatórios de entrada do firmware (o app recebe mensagens de troca de DPI/polling pelo teclado).
