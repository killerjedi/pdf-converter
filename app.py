import os
import sys
from pathlib import Path

import fitz  # PyMuPDF
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QListWidget, QListWidgetItem, QFileDialog, QLineEdit,
    QComboBox, QSpinBox, QProgressBar, QMessageBox, QGroupBox, QFormLayout,
    QAbstractItemView, QCheckBox
)


class DropList(QListWidget):
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = []
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".pdf") and os.path.isfile(path):
                paths.append(path)
        if paths:
            self.files_dropped.emit(paths)
        event.acceptProposedAction()


class ConvertWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(int, str)
    failed = Signal(str)

    def __init__(self, files, output_dir, image_format, dpi, start_number, digits):
        super().__init__()
        self.files = files
        self.output_dir = Path(output_dir)
        self.image_format = image_format.lower()
        self.dpi = dpi
        self.start_number = start_number
        self.digits = digits
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            total_pages = 0
            for file in self.files:
                with fitz.open(file) as doc:
                    if doc.needs_pass:
                        raise RuntimeError(f"PDF 有密码保护，暂时无法转换：{Path(file).name}")
                    total_pages += doc.page_count

            done = 0
            number = self.start_number
            scale = self.dpi / 72.0
            matrix = fitz.Matrix(scale, scale)

            for file in self.files:
                if self._cancel:
                    self.finished_ok.emit(done, "转换已取消")
                    return
                with fitz.open(file) as doc:
                    for page_index in range(doc.page_count):
                        if self._cancel:
                            self.finished_ok.emit(done, "转换已取消")
                            return
                        page = doc.load_page(page_index)
                        pix = page.get_pixmap(matrix=matrix, alpha=False)
                        suffix = "png" if self.image_format == "PNG" else "jpg"
                        filename = f"{number:0{self.digits}d}.{suffix}"
                        target = self.output_dir / filename

                        # Never silently overwrite an existing image.
                        if target.exists():
                            raise RuntimeError(
                                f"输出文件已存在：{target}\n请更换空目录，或先移走已有图片。"
                            )

                        if self.image_format == "PNG":
                            pix.save(str(target))
                        else:
                            target.write_bytes(pix.tobytes("jpeg", jpg_quality=95))

                        number += 1
                        done += 1
                        self.progress.emit(done, total_pages, f"{Path(file).name} · 第 {page_index + 1} 页")

            self.finished_ok.emit(done, "转换完成")
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PDF 连续编号转图片")
        self.resize(820, 650)
        self.worker = None

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        title = QLabel("PDF 连续编号转图片")
        title.setStyleSheet("font-size: 23px; font-weight: 700;")
        subtitle = QLabel("添加多份 PDF，按列表顺序转换到同一目录，页码跨文件连续递增。")
        subtitle.setStyleSheet("color: #667085;")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        files_group = QGroupBox("PDF 文件（支持拖放；列表顺序就是转换顺序）")
        files_layout = QVBoxLayout(files_group)
        self.file_list = DropList()
        self.file_list.setMinimumHeight(230)
        self.file_list.files_dropped.connect(self.add_files)
        self.file_list.setStyleSheet(
            "QListWidget { border: 1px dashed #98A2B3; border-radius: 8px; padding: 6px; }"
            "QListWidget::item { padding: 7px; }"
        )
        files_layout.addWidget(self.file_list)

        file_buttons = QHBoxLayout()
        self.add_btn = QPushButton("添加 PDF")
        self.add_folder_btn = QPushButton("添加文件夹")
        self.recursive_check = QCheckBox("包含子文件夹")
        self.remove_btn = QPushButton("移除选中")
        self.up_btn = QPushButton("上移")
        self.down_btn = QPushButton("下移")
        self.clear_btn = QPushButton("清空")
        for button in (self.add_btn, self.add_folder_btn, self.remove_btn, self.up_btn, self.down_btn, self.clear_btn):
            file_buttons.addWidget(button)
        file_buttons.addWidget(self.recursive_check)
        file_buttons.addStretch()
        files_layout.addLayout(file_buttons)
        layout.addWidget(files_group)

        self.add_btn.clicked.connect(self.choose_files)
        self.add_folder_btn.clicked.connect(self.choose_folder)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.up_btn.clicked.connect(lambda: self.move_selected(-1))
        self.down_btn.clicked.connect(lambda: self.move_selected(1))
        self.clear_btn.clicked.connect(self.file_list.clear)

        settings_group = QGroupBox("转换设置")
        form = QFormLayout(settings_group)

        out_row = QHBoxLayout()
        self.output_edit = QLineEdit(str(Path.home() / "Pictures" / "PDF导出"))
        self.output_edit.setPlaceholderText("选择输出文件夹")
        self.browse_btn = QPushButton("浏览…")
        out_row.addWidget(self.output_edit, 1)
        out_row.addWidget(self.browse_btn)
        out_widget = QWidget()
        out_widget.setLayout(out_row)
        form.addRow("输出目录", out_widget)
        self.browse_btn.clicked.connect(self.choose_output)

        self.format_combo = QComboBox()
        self.format_combo.addItems(["PNG", "JPG"])
        form.addRow("图片格式", self.format_combo)

        self.start_spin = QSpinBox()
        self.start_spin.setRange(0, 999999999)
        self.start_spin.setValue(1)
        form.addRow("起始编号", self.start_spin)

        self.digits_spin = QSpinBox()
        self.digits_spin.setRange(1, 9)
        self.digits_spin.setValue(3)
        form.addRow("编号位数（补零）", self.digits_spin)

        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(36, 1200)
        self.dpi_spin.setValue(200)
        self.dpi_spin.setSuffix(" DPI")
        form.addRow("图片分辨率", self.dpi_spin)
        layout.addWidget(settings_group)

        self.preview = QLabel("文件名预览：001.png、002.png、003.png")
        self.preview.setStyleSheet("color: #475467; padding: 2px;")
        layout.addWidget(self.preview)
        self.start_spin.valueChanged.connect(self.update_preview)
        self.digits_spin.valueChanged.connect(self.update_preview)
        self.format_combo.currentTextChanged.connect(self.update_preview)

        self.progress_label = QLabel("等待添加 PDF 文件")
        layout.addWidget(self.progress_label)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        bottom = QHBoxLayout()
        bottom.addStretch()
        self.cancel_btn = QPushButton("取消转换")
        self.cancel_btn.setEnabled(False)
        self.start_btn = QPushButton("开始转换")
        self.start_btn.setMinimumWidth(150)
        self.start_btn.setStyleSheet(
            "QPushButton { background: #2563eb; color: white; font-weight: 600; padding: 10px 22px; border-radius: 6px; }"
            "QPushButton:disabled { background: #98A2B3; }"
        )
        bottom.addWidget(self.cancel_btn)
        bottom.addWidget(self.start_btn)
        layout.addLayout(bottom)

        self.start_btn.clicked.connect(self.start_conversion)
        self.cancel_btn.clicked.connect(self.cancel_conversion)
        self.update_preview()

        self.setStyleSheet("""
            QMainWindow, QWidget { background: #f7f8fa; color: #1d2939; font-size: 13px; }
            QGroupBox { border: 1px solid #d0d5dd; border-radius: 8px; margin-top: 10px; padding: 12px; font-weight: 600; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
            QPushButton { padding: 7px 12px; border: 1px solid #d0d5dd; border-radius: 6px; background: white; }
            QPushButton:hover { background: #eef2f6; }
            QLineEdit, QSpinBox, QComboBox { padding: 7px; border: 1px solid #d0d5dd; border-radius: 6px; background: white; }
            QProgressBar { border: 1px solid #d0d5dd; border-radius: 5px; text-align: center; background: white; min-height: 18px; }
            QProgressBar::chunk { background: #2563eb; border-radius: 4px; }
        """)

    def add_files(self, paths):
        existing = {self.file_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.file_list.count())}
        for path in paths:
            path = os.path.abspath(path)
            if path not in existing:
                item = QListWidgetItem(Path(path).name)
                item.setToolTip(path)
                item.setData(Qt.ItemDataRole.UserRole, path)
                self.file_list.addItem(item)
                existing.add(path)
        self.update_preview()

    def choose_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择 PDF 文件", "", "PDF 文件 (*.pdf)")
        if paths:
            self.add_files(paths)

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择包含 PDF 的文件夹", "")
        if not folder:
            return
        root = Path(folder)
        pattern = "**/*.pdf" if self.recursive_check.isChecked() else "*.pdf"
        paths = sorted((str(p) for p in root.glob(pattern) if p.is_file()), key=lambda x: x.casefold())
        if not paths:
            QMessageBox.information(self, "没有找到 PDF", "所选文件夹中没有找到 PDF 文件。")
            return
        before = self.file_list.count()
        self.add_files(paths)
        added = self.file_list.count() - before
        QMessageBox.information(self, "添加完成", f"找到 {len(paths)} 份 PDF，新增 {added} 份（已自动跳过重复文件）。")

    def remove_selected(self):
        for item in self.file_list.selectedItems():
            self.file_list.takeItem(self.file_list.row(item))
        self.update_preview()

    def move_selected(self, direction):
        rows = sorted({self.file_list.row(item) for item in self.file_list.selectedItems()})
        if not rows:
            return
        if direction < 0:
            for row in rows:
                if row > 0:
                    item = self.file_list.takeItem(row)
                    self.file_list.insertItem(row - 1, item)
                    item.setSelected(True)
        else:
            for row in reversed(rows):
                if row < self.file_list.count() - 1:
                    item = self.file_list.takeItem(row)
                    self.file_list.insertItem(row + 1, item)
                    item.setSelected(True)
        self.update_preview()

    def choose_output(self):
        path = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output_edit.text())
        if path:
            self.output_edit.setText(path)

    def update_preview(self):
        start = self.start_spin.value()
        digits = self.digits_spin.value()
        ext = self.format_combo.currentText().lower()
        examples = "、".join(f"{n:0{digits}d}.{ext}" for n in range(start, start + 3))
        self.preview.setText(f"文件名预览：{examples}")

    def start_conversion(self):
        files = [self.file_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.file_list.count())]
        if not files:
            QMessageBox.warning(self, "尚未添加文件", "请先添加至少一份 PDF。")
            return
        output = self.output_edit.text().strip()
        if not output:
            QMessageBox.warning(self, "缺少输出目录", "请选择输出目录。")
            return
        self.progress.setValue(0)
        self.progress_label.setText("正在读取 PDF 页数…")
        self.set_busy(True)
        self.worker = ConvertWorker(
            files, output, self.format_combo.currentText(), self.dpi_spin.value(),
            self.start_spin.value(), self.digits_spin.value()
        )
        self.worker.progress.connect(self.on_progress)
        self.worker.finished_ok.connect(self.on_finished)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def set_busy(self, busy):
        self.start_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)
        self.add_btn.setEnabled(not busy)
        self.add_folder_btn.setEnabled(not busy)
        self.recursive_check.setEnabled(not busy)
        self.remove_btn.setEnabled(not busy)
        self.up_btn.setEnabled(not busy)
        self.down_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(not busy)

    def on_progress(self, done, total, message):
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self.progress_label.setText(f"{done} / {total} 页  ·  {message}")

    def cancel_conversion(self):
        if self.worker:
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.progress_label.setText("正在安全停止…")

    def on_finished(self, count, message):
        self.set_busy(False)
        self.progress_label.setText(f"{message}：已处理 {count} 页")
        if message == "转换完成":
            QMessageBox.information(self, "完成", f"已转换 {count} 页。\n输出目录：{self.output_edit.text()}")
        else:
            QMessageBox.information(self, "已停止", f"{message}，已完成 {count} 页。")

    def on_failed(self, message):
        self.set_busy(False)
        self.progress_label.setText("转换失败")
        QMessageBox.critical(self, "转换失败", message)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
