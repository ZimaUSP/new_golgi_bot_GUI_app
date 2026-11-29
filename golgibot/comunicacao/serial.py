import time

from serial import Serial

from golgibot.dados.configuracao import get_coordinates, get_setting
from golgibot.dados.dispensacoes import get_item_dispensed_count


class ArduinoCommunication:
    def __init__(self, baudrate=9600):
        self.baudrate = baudrate
        self.ser = None

    def connect(self, port):
        """Abre a porta serial. Retorna True em sucesso, False em falha."""
        try:
            self.ser = Serial(port, self.baudrate, timeout=2.0)
            # ESP32 reinicia quando a porta é aberta (DTR). Damos tempo
            # para o boot terminar e descartamos o lixo do boot.
            time.sleep(2.5)
            self.ser.reset_input_buffer()
            return True
        except Exception as e:
            print(f"[ESP] Falha ao conectar em {port}: {e}")
            self.ser = None
            return False

    def send_message(self, message):
        """
        Envia bytes e espera o 'COLLECTED' da ESP32.

        message: bytes (ex.: b"coord:20.0,10.0\n")
        Retorna a última linha recebida da ESP (str) ou None em erro.
        """
        if self.ser is None:
            return None
        try:
            self.ser.write(message)
            self.ser.flush()

            # Lê até encontrar COLLECTED; ignora qualquer outra linha (logs de boot, ecos, etc.)
            deadline = time.time() + 100.0  # timeout total por comando
            while time.time() < deadline:
                linha = self.ser.readline().decode(errors="ignore").strip()
                if not linha:
                    continue
                print(f"[ESP] {linha}")
                if linha == "COLLECTED":
                    return linha
            print("[ESP] timeout esperando COLLECTED")
            return None
        except Exception as e:
            print(f"[ESP] Erro ao enviar: {e}")
            return None

    def close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None


def _get_esp_port():
    return get_setting("esp_port", "") or ""


def _enviar_coordenadas_lote(items):
    """
    Envia coordenadas para a ESP32, UMA mensagem por UNIDADE física a dispensar.
    Ex.: Dipirona x2 -> envia 'coord:X,Z' duas vezes para a posição da Dipirona.
         Omeprazol x1 -> envia 'coord:X,Z' uma vez.
    Se 3 medicamentos diferentes têm a mesma posição, a posição é repetida 3 vezes.
    Retorna (ok: bool, erros: list[str], enviados: list[str]).
    """
    port = _get_esp_port()
    if not port:
        return False, ["porta ESP não configurada"], []

    # Monta a lista de envios: um por unidade pendente
    envios = []
    for item in items:
        label = item.get("position_label")
        if not label:
            return False, [f"{item.get('name')}: medicamento sem posição cadastrada"], []

        coords = get_coordinates(label)
        if not coords:
            return False, [f"{item.get('name')} ({label}): coordenadas não cadastradas"], []

        qty = int(item.get("quantity") or 1)
        already = get_item_dispensed_count(item["id"])
        remaining = max(qty - already, 0)

        # Uma entrada por unidade pendente (repetidas inclusas)
        for i in range(remaining):
            envios.append((label, item.get("name"), coords[0], coords[1], already + i + 1, qty))

    if not envios:
        return True, [], []   # nada a enviar

    comm = ArduinoCommunication()
    if not comm.connect(port):
        return False, [f"não foi possível conectar em {port}"], []

    enviados = []
    try:
        for label, nome, x, z, num, total in envios:
            payload = f"coord:{x:.1f},{z:.1f}\n"
            if comm.send_message(payload.encode("utf-8")) != "COLLECTED":
                return False, [f"{nome} unidade {num}/{total} ({label}): sem confirma\u00e7\u00e3o do controlador"], enviados
            enviados.append(f"{nome} \u2014 unidade {num}/{total} ({label}) \u2192 {payload}")
        return True, [], enviados
    finally:
        comm.close()
