# Monitoramento de Admissão e Exaustão (CODESYS + Python)

Monitoramento em Python das válvulas de admissão e exaustão de um tanque,
simulado no **Factory IO** e controlado por um CLP virtual no **CODESYS** (ladder).
O Python lê os dados do CLP por **Modbus TCP**.

## Como funciona

- **CODESYS (ladder):** dois pulsos (TP) de 8,8 s. A rede 1 liga a admissão
  (`val_adm`) e a rede 2 liga a exaustão (`val_eva`).
- **CODESYS (ST):** o programa `PRG_Monitor` empacota o estado das válvulas e o
  tempo restante de cada pulso na `GVL_Monitor` (`wStatus`, `timer_adm`, `timer_exa`).
- **Servidor Modbus TCP no CODESYS (porta 5020):** expõe essas três variáveis
  como input registers 0, 1 e 2.
- **Python (`monitor.py`):** lê os registradores e:
  - mostra o estado de cada válvula ao vivo, com o tempo restante;
  - conta os ciclos de abertura;
  - mede a duração real de cada abertura;
  - gera alarmes (válvulas abertas ao mesmo tempo, tempo acima do programado,
    falha de comunicação);
  - grava os eventos em `log_admissao_exaustao.csv`.

## Mapa de registradores (input registers, FC04)

| Registrador | Variável CODESYS         | Conteúdo                                 |
|-------------|--------------------------|------------------------------------------|
| 0           | `GVL_Monitor.wStatus`    | bit 0 = admissão, bit 1 = exaustão       |
| 1           | `GVL_Monitor.timer_adm`  | tempo restante do pulso da admissão (ms) |
| 2           | `GVL_Monitor.timer_exa`  | tempo restante do pulso da exaustão (ms) |

## Requisitos

- CODESYS V3.5 com Control Win SL
- Factory IO
- Python 3 e a biblioteca `pymodbus`

## Como usar

1. Abra `monitoramento_tanque.project` no CODESYS, compile (F11), faça login
   (Alt+F8) e dê Start (F5).
2. Confirme que o `ModbusTCP_Server_Device` está na porta **5020** e com as
   saídas mapeadas para `GVL_Monitor`.
3. No terminal, instale as dependências e rode o monitor:

```bash
pip install -r requirements.txt
python monitor.py
```

4. Acione `liga` e `desligar` (no Factory IO ou forçando valores no CODESYS)
   e acompanhe o terminal. Para encerrar, use `Ctrl+C`: o resumo do
   monitoramento é exibido e o log fica salvo em CSV.

## Configurações do script

No topo do `monitor.py`: `HOST`, `PORT`, `UNIT_ID`, `INTERVALO_LEITURA`,
`TEMPO_PULSO` e `MARGEM_ALARME`.

## Estrutura do projeto

```
monitor.py                     # monitoramento em Python
monitoramento_tanque.project   # projeto CODESYS (adicione este arquivo)
requirements.txt
README.md
```
