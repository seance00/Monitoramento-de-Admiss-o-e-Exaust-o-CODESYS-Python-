"""
Monitoramento de Admissão e Exaustão - CODESYS (Modbus TCP) + Python

Input registers lidos do ModbusTCP_Server_Device do CODESYS (porta 5020):
    reg 0 -> wStatus   (bit0 = val_adm, bit1 = val_eva)
    reg 1 -> timer_adm (ms restantes do pulso da admissão)
    reg 2 -> timer_exa (ms restantes do pulso da exaustão)
"""

import csv
import sys
import time
from datetime import datetime

from pymodbus.client import ModbusTcpClient

# ----------------------------------------------------------------------
# CONFIGURAÇÕES
# ----------------------------------------------------------------------
HOST = "127.0.0.1"
PORT = 5020
UNIT_ID = 1
ENDERECO_INICIAL = 0
QTD_REGISTROS = 3

INTERVALO_LEITURA = 0.2   # segundos entre leituras
TEMPO_PULSO = 8.8         # duração programada nos TP do CODESYS (s)
MARGEM_ALARME = 1.0       # folga antes de acusar tempo excessivo (s)
ARQUIVO_LOG = "log_admissao_exaustao.csv"

BIT_ADMISSAO = 0
BIT_EXAUSTAO = 1


# ----------------------------------------------------------------------
# CONEXÃO COM O CODESYS
# ----------------------------------------------------------------------
def conectar():
    """Cria o cliente Modbus e tenta conectar. Retorna o cliente ou None."""
    client = ModbusTcpClient(HOST, port=PORT, timeout=2)
    if client.connect():
        return client
    client.close()
    return None


def ler_registradores(client):
    """Lê os input registers. Retorna a lista de valores ou None se falhar."""
    for kwargs in ({"device_id": UNIT_ID}, {"slave": UNIT_ID}, {}):
        try:
            resp = client.read_input_registers(
                address=ENDERECO_INICIAL, count=QTD_REGISTROS, **kwargs
            )
        except TypeError:
            continue
        except Exception:
            return None
        if resp is None or resp.isError():
            return None
        return resp.registers
    return None


# ----------------------------------------------------------------------
# LÓGICA DE MONITORAMENTO
# ----------------------------------------------------------------------
class Equipamento:
    def __init__(self, nome):
        self.nome = nome
        self.ligado = False
        self.inicio = None
        self.ciclos = 0
        self.tempo_total = 0.0
        self.ultima_duracao = 0.0
        self.alarme_tempo = False

    def tempo_ligado_agora(self):
        return time.time() - self.inicio if self.ligado else 0.0

    def atualizar(self, novo_estado):
        """Atualiza o estado e retorna 'LIGOU', 'DESLIGOU' ou None."""
        agora = time.time()
        if novo_estado and not self.ligado:
            self.ligado = True
            self.inicio = agora
            self.ciclos += 1
            self.alarme_tempo = False
            return "LIGOU"
        if not novo_estado and self.ligado:
            self.ligado = False
            self.ultima_duracao = agora - self.inicio
            self.tempo_total += self.ultima_duracao
            self.inicio = None
            return "DESLIGOU"
        return None


# ----------------------------------------------------------------------
# REGISTRO E MENSAGENS
# ----------------------------------------------------------------------
def registrar(writer, arquivo, evento, adm, exa, detalhe=""):
    hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    writer.writerow([
        hora, evento,
        int(adm.ligado), int(exa.ligado),
        adm.ciclos, exa.ciclos,
        f"{adm.ultima_duracao:.2f}", f"{exa.ultima_duracao:.2f}",
        detalhe,
    ])
    arquivo.flush()


def mostrar_evento(texto):
    hora = datetime.now().strftime("%H:%M:%S")
    print(f"\n[{hora}] {texto}")


def linha_status(adm, exa, t_adm_ms, t_exa_ms):
    def txt(eq, t_ms):
        if eq.ligado:
            return f"ABERTA  (restam {t_ms/1000:4.1f}s)"
        return "FECHADA"
    return (f"ADMISSÃO: {txt(adm, t_adm_ms):<24} | "
            f"EXAUSTÃO: {txt(exa, t_exa_ms):<24} | "
            f"ciclos A/E: {adm.ciclos}/{exa.ciclos}")


def resumo_final(adm, exa, inicio_monitor):
    total = time.time() - inicio_monitor
    print("\n\n===== RESUMO DO MONITORAMENTO =====")
    print(f"Tempo monitorado: {total:.1f} s")
    for eq in (adm, exa):
        media = eq.tempo_total / eq.ciclos if eq.ciclos else 0.0
        print(f"{eq.nome}: {eq.ciclos} ciclo(s), "
              f"{eq.tempo_total:.1f} s ligado, média {media:.2f} s/ciclo")
    print(f"Log salvo em: {ARQUIVO_LOG}")


# ----------------------------------------------------------------------
# PROGRAMA PRINCIPAL
# ----------------------------------------------------------------------
def main():
    print(f"Conectando ao CODESYS em {HOST}:{PORT} ...")
    client = conectar()
    if client is None:
        sys.exit("Não conectou. Confira: CLP em RUN, servidor Modbus no CODESYS e porta 5020.")
    print("Conectado. Pressione Ctrl+C para encerrar.\n")

    adm = Equipamento("Admissão")
    exa = Equipamento("Exaustão")
    ambos_alarmado = False
    inicio_monitor = time.time()

    with open(ARQUIVO_LOG, "a", newline="", encoding="utf-8") as arquivo:
        writer = csv.writer(arquivo, delimiter=";")
        if arquivo.tell() == 0:
            writer.writerow([
                "hora", "evento", "admissao", "exaustao",
                "ciclos_adm", "ciclos_exa",
                "duracao_adm_s", "duracao_exa_s", "detalhe",
            ])
        registrar(writer, arquivo, "INICIO_MONITORAMENTO", adm, exa)

        try:
            while True:
                regs = ler_registradores(client)

                if regs is None:
                    mostrar_evento("ALARME: falha de comunicação com o CODESYS. Reconectando...")
                    registrar(writer, arquivo, "FALHA_COMUNICACAO", adm, exa)
                    client.close()
                    time.sleep(2)
                    client = conectar() or client
                    continue

                status, t_adm_ms, t_exa_ms = regs[0], regs[1], regs[2]
                adm_on = bool(status >> BIT_ADMISSAO & 1)
                exa_on = bool(status >> BIT_EXAUSTAO & 1)

                ev = adm.atualizar(adm_on)
                if ev == "LIGOU":
                    mostrar_evento(f"Admissão ABERTA (ciclo {adm.ciclos})")
                    registrar(writer, arquivo, "ADMISSAO_LIGOU", adm, exa)
                elif ev == "DESLIGOU":
                    mostrar_evento(f"Admissão FECHADA após {adm.ultima_duracao:.2f} s")
                    registrar(writer, arquivo, "ADMISSAO_DESLIGOU", adm, exa)

                ev = exa.atualizar(exa_on)
                if ev == "LIGOU":
                    mostrar_evento(f"Exaustão ABERTA (ciclo {exa.ciclos})")
                    registrar(writer, arquivo, "EXAUSTAO_LIGOU", adm, exa)
                elif ev == "DESLIGOU":
                    mostrar_evento(f"Exaustão FECHADA após {exa.ultima_duracao:.2f} s")
                    registrar(writer, arquivo, "EXAUSTAO_DESLIGOU", adm, exa)

                if adm_on and exa_on and not ambos_alarmado:
                    ambos_alarmado = True
                    mostrar_evento("ALARME: admissão e exaustão ABERTAS AO MESMO TEMPO!")
                    registrar(writer, arquivo, "ALARME_SIMULTANEO", adm, exa)
                if not (adm_on and exa_on):
                    ambos_alarmado = False

                limite = TEMPO_PULSO + MARGEM_ALARME
                for eq in (adm, exa):
                    if eq.ligado and not eq.alarme_tempo and eq.tempo_ligado_agora() > limite:
                        eq.alarme_tempo = True
                        det = f"{eq.tempo_ligado_agora():.1f}s > limite {limite:.1f}s"
                        mostrar_evento(f"ALARME: {eq.nome} aberta além do tempo ({det})")
                        registrar(writer, arquivo, f"ALARME_TEMPO_{eq.nome.upper()}",
                                  adm, exa, det)

                print("\r" + linha_status(adm, exa, t_adm_ms, t_exa_ms) + "   ",
                      end="", flush=True)

                time.sleep(INTERVALO_LEITURA)

        except KeyboardInterrupt:
            pass
        finally:
            registrar(writer, arquivo, "FIM_MONITORAMENTO", adm, exa)
            client.close()
            resumo_final(adm, exa, inicio_monitor)


if __name__ == "__main__":
    main()
