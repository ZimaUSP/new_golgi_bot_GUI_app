"""Regression checks using real Tk widgets and an isolated, fictitious SQLite database."""
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch
import importlib
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from golgibot.dados import conexao
from golgibot.dados.configuracao import get_coordinates, get_setting, set_coordinates
from golgibot.dados.dispensacoes import get_item_dispensed_count
from golgibot.dados.esquema import create_tables
from golgibot.dados.estoque import add_medicine_type, add_stock_unit, get_stock_unit_by_qrcode, list_medicines
from golgibot.dados.usuarios import add_user, check_user
from golgibot.dados.prescricoes import create_prescription, get_prescription_items, get_prescriptions
from golgibot.ui import dispensacao, equipamento, estoque, relatorios, usabilidade, usuarios
from golgibot.ui.componentes import Page, bind_page_scroll
from golgibot.ui.prescricao import PrescricaoApp
from golgibot.ui.stock_grid import StockGrid
from golgibot.ui.tabela import DataTable, TableColumn
from golgibot.ui.tema import COLORS, configure_window, create_window
from golgibot.ui.widgets import FormField

RESOLUTIONS = ((480, 320), (1024, 768), (1280, 720), (1366, 768), (1920, 1080))
VALIDITY = "2099-01-01"


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def fill(entry, value):
    entry.delete(0, tk.END)
    entry.insert(0, value)


class InterfaceTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = create_window()
        cls.addClassCleanup(cls.root.destroy)
        bind_page_scroll(cls.root)

    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(conexao, "DATABASE_NAME", self.folder / "golgi-ui-test.db"))
        create_tables()
        for method in ("showinfo", "showerror", "showwarning", "askyesno"):
            self.enterContext(patch(f"tkinter.messagebox.{method}", return_value=True))
        # Serial access is blocked even if a test unexpectedly reaches pyserial.
        self.enterContext(patch("golgibot.comunicacao.serial.Serial", side_effect=AssertionError("Real serial access")))
        add_user("Fake pharmacist", "9001", "fake", 1)
        add_user("Fake operator", "9002", "fake", 2)
        add_medicine_type("Fake medicine", "5 mg", "", "", "", 1, 1, 2)
        self.medicine = list_medicines()[0]["id"]
        add_stock_unit(self.medicine, "FAKE-1", "", VALIDITY, "", "", "9001")
        add_stock_unit(self.medicine, "FAKE-2", "", VALIDITY, "", "", "9002")
        set_coordinates("1-A", 10, 20)
        configure_window(self.root, (1280, 720), (480, 320))
        self.root.report_callback_exception = self.callback_error
        self.errors = []
        self.root.update()
        self.root.focus_force()
        self.root.update()

    def tearDown(self):
        for child in self.root.winfo_children():
            child.destroy()
        self.root._app_shell = None
        self.root.attributes("-fullscreen", False)
        self.sync()

    def callback_error(self, kind, value, traceback):
        self.errors.append(value.with_traceback(traceback))

    def sync(self):
        self.root.update()
        if self.errors:
            raise self.errors[0]

    @property
    def page(self):
        shell = getattr(self.root, "_app_shell", None)
        if shell:
            return shell.current_page
        return next(child for child in self.root.winfo_children() if isinstance(child, Page))

    def button(self, label, parent=None):
        return next(w for w in widgets(parent or self.page)
                    if isinstance(w, (ctk.CTkButton, ttk.Button)) and w.cget("text") == label)

    def field(self, label):
        return next(w.entry for w in widgets(self.page) if isinstance(w, FormField) and any(
            isinstance(child, ctk.CTkLabel) and child.cget("text") == label for child in w.winfo_children()))

    def login(self, user="9001"):
        usuarios.mostrar_login(self.root)
        self.sync()
        self.assertIsNotNone(usuarios.fazer_login(self.root, user, "wrong"))
        self.assertIsNone(usuarios.fazer_login(self.root, user, "fake"))
        self.sync()

    def resize(self, width, height):
        if self.root.attributes("-fullscreen"):
            self.root.attributes("-fullscreen", False)
            self.sync()
        scale = ctk.ScalingTracker.get_window_scaling(self.root)
        if (width, height) == RESOLUTIONS[0]:
            # O tamanho mínimo do aplicativo é definido em unidades lógicas.
            logical_width, logical_height = width, height
            expected = round(width * scale), round(height * scale)
        else:
            logical_width, logical_height = round(width / scale), round(height / scale)
            expected = width, height
        self.root.geometry(f"{logical_width}x{logical_height}+0+0")
        self.sync()
        actual = self.root.winfo_width(), self.root.winfo_height()
        screen = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if actual != expected and expected == screen:
            self.root.attributes("-fullscreen", True)
            self.sync()
            actual = self.root.winfo_width(), self.root.winfo_height()
        # O gerenciador pode limitar a janela às dimensões do monitor de teste.
        for measured, target, limit in zip(actual, expected, screen):
            if target <= limit:
                self.assertLessEqual(abs(measured - target), 1, (actual, expected, screen))

    def resize_pages(self, page):
        for width, height in RESOLUTIONS:
            with self.subTest(page=str(page.title), requested=(width, height)):
                self.resize(width, height)
                self.assertTrue(page.winfo_viewable())
                self.assertGreater(page.canvas.winfo_width(), 0)
                self.assertGreater(page.canvas.winfo_height(), 0)
                for bar in page.grid_slaves(row=2):
                    for button in bar.winfo_children():
                        if button.winfo_ismapped():
                            self.assertLessEqual(button.winfo_rooty() + button.winfo_height(),
                                                 self.root.winfo_rooty() + self.root.winfo_height())

    def test_combobox_scrolls_page_without_changing_selection(self):
        self.login()
        relatorios.mostrar_relatorios(self.root, "9001")
        self.resize(480, 320)
        combo = next(w for w in widgets(self.page) if isinstance(w, ttk.Combobox) and len(w.cget("values")) > 2)
        combo.current(1)
        combo.focus_force()
        combo.selection_range(0, tk.END)
        self.sync()

        selected = combo.get()
        self.page.canvas.yview_moveto(0)
        self.sync()
        if self.root.tk.call("tk", "windowingsystem") == "x11":
            combo.event_generate("<Button-5>")
        else:
            combo.event_generate("<MouseWheel>", delta=-120)
        self.sync()
        self.assertEqual(combo.get(), selected)
        self.assertGreater(self.page.canvas.yview()[0], 0)

        style = ttk.Style(self.root)
        self.assertEqual(style.lookup("TCombobox", "selectbackground", ("readonly", "focus")), COLORS["surface"])
        self.assertEqual(style.lookup("TCombobox", "selectforeground", ("readonly", "focus")), COLORS["text"])

    def test_layout_navigation_and_profiles(self):
        usuarios.mostrar_login(self.root)
        desktop_form_widths = []
        for width, height in RESOLUTIONS:
            self.resize(width, height)
            self.assertTrue(self.button("Entrar no sistema").winfo_viewable())
            institutional, auth = self.page.winfo_children()
            self.assertEqual(auth.cget("bg"), COLORS["background"])
            self.assertEqual(auth.winfo_height(), self.page.winfo_height())
            self.assertEqual(auth.winfo_rootx() + auth.winfo_width(), self.page.winfo_rootx() + self.page.winfo_width())
            if (width, height) == RESOLUTIONS[0]:
                self.assertFalse(institutional.winfo_viewable())
            else:
                desktop_form_widths.append(self.button("Entrar no sistema").winfo_width())
                artwork = next(w for w in widgets(institutional) if isinstance(w, ctk.CTkLabel)
                               and w.cget("text") == "" and w.cget("image") is not None)
                self.assertTrue(artwork.winfo_viewable())
                self.assertGreater(artwork.winfo_width(), 100)
                self.assertLessEqual(artwork.winfo_rooty() + artwork.winfo_height(),
                                     institutional.winfo_rooty() + institutional.winfo_height())
        self.assertGreater(desktop_form_widths[-1], desktop_form_widths[0])
        self.root.attributes("-fullscreen", False)
        self.sync()
        self.root.geometry("782x402+0+0")
        self.sync()
        panel = self.page.winfo_children()[0]
        brand, artwork, details = (panel.grid_slaves(row=row)[0] for row in range(3))
        self.assertTrue(all(w.winfo_viewable() for w in (brand, artwork, details)))
        self.assertGreater(artwork.winfo_height(), 1)
        self.assertLessEqual(brand.winfo_rooty() + brand.winfo_height(), artwork.winfo_rooty())
        self.assertLessEqual(artwork.winfo_rooty() + artwork.winfo_height(), details.winfo_rooty())
        self.assertLessEqual(details.winfo_rooty() + details.winfo_height(),
                             panel.winfo_rooty() + panel.winfo_height())
        nusp = self.field("Número USP")
        nusp.focus_force()
        self.sync()
        nusp._entry.event_generate("<Tab>")
        self.sync()
        password = self.field("Senha")
        self.assertIs(self.root.focus_get(), password._entry)
        self.button("Mostrar").invoke()
        self.assertFalse(password.cget("show"))
        self.button("Ocultar").invoke()
        self.assertTrue(password.cget("show"))
        toggle = self.button("Mostrar")
        toggle.focus_force()
        self.sync()
        toggle.invoke()
        toggle.invoke()
        password.focus_force()
        self.sync()
        self.assertTrue(password.cget("show"))
        self.assertGreater(password.cget("border_width"), nusp.cget("border_width"))
        password._entry.event_generate("<Shift-Tab>")
        self.sync()
        self.assertIs(self.root.focus_get(), nusp._entry)
        self.login()
        pages = (
            usuarios.menu_tipo, dispensacao.mostrar_prescricoes, estoque.cadastrar_medicamento,
            estoque.mostrar_estoque, estoque.gerenciar_estoque, relatorios.mostrar_relatorios,
            usuarios.mostrar_cadastro_usuario, equipamento.mostrar_configuracoes_equipamento,
            equipamento.mostrar_portas, equipamento.mostrar_calibracao,
        )
        with patch.object(equipamento.serial.tools.list_ports, "comports", return_value=[]):
            for open_page in pages:
                open_page(self.root, "9001")
                self.sync()
                self.resize_pages(self.page)
        self.root.attributes("-fullscreen", True)
        self.sync()
        self.assertTrue(self.root.attributes("-fullscreen"))
        self.assertTrue(self.page.winfo_viewable())
        self.root.attributes("-fullscreen", False)
        self.sync()
        self.login("9002")
        operational_page = self.page
        for restricted in (usuarios.mostrar_cadastro_usuario, equipamento.mostrar_portas,
                           equipamento.mostrar_calibracao, estoque.cadastrar_medicamento):
            restricted(self.root, "9002")
            self.sync()
            self.assertIs(self.page, operational_page)
        relatorios.mostrar_relatorios(self.root, "9002")
        self.sync()
        tree = next(w for w in widgets(self.page) if isinstance(w, ttk.Treeview))
        self.assertEqual(len(tree.get_children()), 1)
        self.assertEqual(tree.set(tree.get_children()[0], "qrcode"), "FAKE-2")
        self.sync()

    def test_stock_equipment_and_dispensation(self):
        self.login()
        usuarios.mostrar_cadastro_usuario(self.root, "9001")
        self.sync()
        for name, value in (("Nome completo", "New fictitious account"), ("Número USP", "9003"), ("Senha", "fake")):
            fill(self.field(name), value)
        self.button("Salvar usuário").invoke()
        self.sync()
        self.assertTrue(check_user("9003", "fake"))
        estoque.cadastrar_medicamento(self.root, "9001")
        self.sync()
        fill(self.field("Nome do medicamento"), "Registered by test")
        self.button("Salvar tipo de medicamento").invoke()
        self.sync()
        self.assertIn("Registered by test", [med["name"] for med in list_medicines()])
        estoque.mostrar_estoque(self.root, "9001")
        self.sync()
        grid = next(w for w in widgets(self.page) if isinstance(w, StockGrid))
        grid.focus_force()
        self.sync()
        grid.event_generate("<Right>")
        grid.event_generate("<Return>")
        self.sync()
        self.assertIsNotNone(grid.selected)
        estoque.gerenciar_estoque(self.root, "9001", preselected_medicine_id=self.medicine)
        self.sync()
        fill(self.field("Validade das unidades"), VALIDITY)
        scanner = self.field("Código de barras")
        fill(scanner, "FAKE-3")
        scanner.focus_force()
        self.sync()
        scanner._entry.event_generate("<Return>")
        self.sync()
        self.button("Confirmar reposição").invoke()
        self.sync()
        self.assertEqual(get_stock_unit_by_qrcode("FAKE-3")["medicine_id"], self.medicine)

        with patch.object(equipamento.serial.tools.list_ports, "comports",
                          return_value=[SimpleNamespace(device="SIMULATED", description="Fictitious port")]):
            equipamento.mostrar_portas(self.root, "9001")
            self.sync()
            self.button("Selecionar").invoke()
            self.sync()
            self.assertEqual(get_setting("esp_port"), "SIMULATED")
        set_coordinates("", 7, 8)
        equipamento.mostrar_calibracao(self.root, "9001")
        self.resize(480, 320)
        calibration = next(w for w in widgets(self.page) if isinstance(w, DataTable))
        self.assertEqual(calibration.tree.set("position:", "position"), "")
        entries = [w for w in widgets(self.page) if isinstance(w, ctk.CTkEntry)]
        fill(entries[1], "invalid")
        self.button("Salvar/atualizar").invoke()
        self.sync()
        alert = next(w for w in widgets(self.page) if isinstance(w, ctk.CTkLabel)
                     and w.cget("text").startswith("Não foi possível salvar a coordenada"))
        self.assertLessEqual(alert.winfo_rooty() + alert.winfo_height(),
                             self.page.canvas.winfo_rooty() + self.page.canvas.winfo_height())
        for entry, value in zip(entries, ("1-A", "12", "23"), strict=True):
            fill(entry, value)
        self.button("Salvar/atualizar").invoke()
        self.sync()
        self.assertEqual(get_coordinates("1-A"), (12, 23))

        now = datetime.now()
        pid = create_prescription("Fake doctor", "Clínica Médica", [self.medicine],
                                  date.today().isoformat(), now.strftime("%H:%M"), now.strftime("%H:%M"),
                                  patient_name="Fictitious patient", patient_record="FAKE-REC")
        prescription = next(p for p in get_prescriptions() if p["id"] == pid)
        item = get_prescription_items(pid)[0]
        dispensacao.mostrar_dispensacao(self.root, "9001", prescription)
        self.sync()
        self.resize_pages(self.page)
        before_collection = self.page
        with (
            patch("golgibot.comunicacao.serial.ArduinoCommunication") as controller,
            patch.object(dispensacao.messagebox, "askyesno", return_value=False) as ask,
        ):
            controller.return_value.connect.return_value = True
            controller.return_value.send_message.return_value = None
            self.button("Dispensar todos").invoke()
            ask.assert_called_once()
            controller.return_value.close.assert_called_once()
        self.assertIs(self.page, before_collection)
        self.assertIsNone(self.root.grab_current())

        release = Event()
        animation_images = []

        def observe_animation(deadline):
            observing = False
            try:
                dialog = self.root.grab_current()
                if isinstance(dialog, ctk.CTkToplevel):
                    image = next((widget.cget("image") for widget in widgets(dialog)
                                  if isinstance(widget, ctk.CTkLabel) and widget.cget("image")), None)
                    if image is not None and (not animation_images or animation_images[-1] is not image):
                        animation_images.append(image)
                if len(animation_images) == 2:
                    self.root._app_shell.close_app()
                elif monotonic() < deadline:
                    self.root.after(30, observe_animation, deadline)
                    observing = True
            finally:
                if not observing:
                    release.set()

        def controller_response(_message):
            if not release.wait(5):
                raise TimeoutError("A interface não avançou enquanto aguardava a coleta simulada.")
            return "COLLECTED"

        with patch("golgibot.comunicacao.serial.ArduinoCommunication") as controller:
            controller.return_value.connect.return_value = True
            controller.return_value.send_message.side_effect = controller_response
            self.root.after(0, lambda: observe_animation(monotonic() + 3))
            self.button("Dispensar todos").invoke()
            self.sync()
            controller.return_value.connect.assert_called_once_with("SIMULATED")
            controller.return_value.send_message.assert_called_once_with(b"coord:12.0,23.0\n")
            controller.return_value.close.assert_called_once()
        self.assertEqual(len(animation_images), 2)
        self.assertIsNot(animation_images[0], animation_images[1])
        self.assertIsNone(self.root.grab_current())
        self.resize_pages(self.page)
        barcode = next(w for w in widgets(self.page) if isinstance(w, ctk.CTkEntry))
        fill(barcode, "INVALID")
        self.button("Confirmar baixa").invoke()
        self.sync()
        self.assertEqual(get_item_dispensed_count(item["id"]), 0)
        fill(barcode, "FAKE-1")
        self.button("Confirmar baixa").invoke()
        self.sync()
        self.assertEqual(get_item_dispensed_count(item["id"]), 1)
        self.button("Relatórios da dispensação").invoke()
        self.sync()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, ctk.CTkToplevel))
        self.button("Fechar", dialog).invoke()
        self.button("Estornar medicamento").invoke()
        self.sync()
        self.button("Confirmar estorno").invoke()
        self.sync()
        self.assertEqual(get_item_dispensed_count(item["id"]), 0)

    def test_table_refresh_preserves_existing_items(self):
        table = DataTable(self.root, (TableColumn("name", "Name", sortable=True),))
        table.pack()
        table.set_rows({"a": ("A",), "b": ("B",)})
        table.tree.selection_set("b")
        table.tree.focus("b")
        with patch.object(table.tree, "insert", wraps=table.tree.insert) as insert:
            table.set_rows({"a": ("AA",), "b": ("B",), "c": ("C",)})
            insert.assert_called_once_with("", "end", iid="c", values=("C",))
        self.assertEqual(table.tree.selection(), ("b",))
        self.assertEqual(table.tree.focus(), "b")
        table.sort_by("name")
        table.set_rows({"a": ("Z",), "b": ("B",)})
        self.assertEqual(table.tree.get_children(), ("b", "a"))
        self.assertEqual(table.tree.set("a", "name"), "Z")

    def test_windows_and_simulator(self):
        self.login()
        relatorios.mostrar_relatorios(self.root, "9001")
        self.sync()
        tree = next(w for w in widgets(self.page) if isinstance(w, ttk.Treeview))
        tree.selection_set(tree.get_children()[0])
        self.sync()
        self.button("Ver detalhes").invoke()
        self.sync()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, ctk.CTkToplevel))
        self.assertIs(dialog.grab_current(), dialog)
        self.button("Fechar", dialog).invoke()
        pdf_path = self.folder / "report.pdf"
        with patch("golgibot.ui.documentos.filedialog.asksaveasfilename", return_value=str(pdf_path)):
            self.button("Salvar PDF").invoke()
        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF"))
        with patch.object(relatorios.tempfile, "gettempdir", return_value=str(self.folder)):
            self.button("Gerar CSV completo").invoke()
        csv_path, = self.folder.glob("golgi_relatorio_*.csv")
        csv = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("FAKE-1", csv)
        self.assertIn("FAKE-2", csv)
        usabilidade.mostrar_dados_teste_preparados({"medicines": 1})
        self.sync()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, ctk.CTkToplevel))
        self.button("Fechar", dialog).invoke()
        # Python 3.11 must keep independent root bindings when the observer page closes.
        self.root.bind("<Button-1>", lambda _event: None, add="+")
        original_binding = self.root.bind("<Button-1>").strip()
        with patch.object(usabilidade, "DEMO_MODE", True):
            usabilidade.mostrar_modo_teste(self.root, "9001")
            self.sync()
            self.resize_pages(self.page)
            usuarios.menu_tipo(self.root, "9001")
            self.sync()
        self.assertEqual(self.root.bind("<Button-1>").strip(), original_binding)
        self.root._app_shell.logout()
        module = importlib.import_module("golgibot.ui.prescricao")
        with patch.object(module, "carregar_medicamentos_api", return_value=list_medicines()):
            app = PrescricaoApp(self.root)
            complete = tk.BooleanVar(self.root)
            self.root.after(200, lambda: complete.set(True))
            self.root.wait_variable(complete)
            self.sync()
            self.assertTrue(app.medicamentos)
            self.resize_pages(self.page)
            app.adicionar_item()
            self.assertEqual(len(app.itens), 1)


if __name__ == "__main__":
    main(verbosity=2)
