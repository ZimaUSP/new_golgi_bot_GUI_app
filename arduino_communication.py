import time
from serial import Serial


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
            deadline = time.time() + 100.0  # timeout total de 15 s por comando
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