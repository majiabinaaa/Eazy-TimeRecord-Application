"""
Visual build tool for TimeRecord.
Run: python build.py
"""
import sys
import os
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QTextEdit, QFileDialog, QGroupBox,
    QCheckBox
)
from PySide6.QtGui import QFont

PROJECT_ROOT = Path(__file__).parent


class BuildThread(QThread):
    log_signal = Signal(str)
    done_signal = Signal(bool, str)

    def __init__(self, output_dir, onefile=True, console=False):
        super().__init__()
        self.output_dir = output_dir
        self.onefile = onefile
        self.console = console

    def run(self):
        try:
            self.log_signal.emit("Cleaning previous builds...")
            for d in [PROJECT_ROOT / "build", PROJECT_ROOT / "dist"]:
                if d.exists():
                    shutil.rmtree(d)

            self.log_signal.emit(f"Building to: {self.output_dir}")

            args = [
                str(PROJECT_ROOT / "main.py"),
                "--name=TimeRecord",
                "--clean",
                f"--distpath={self.output_dir}",
                "--add-data", f"app{os.pathsep}app",
                "--hidden-import", "PySide6.QtCore",
                "--hidden-import", "PySide6.QtGui",
                "--hidden-import", "PySide6.QtWidgets",
                "--hidden-import", "sqlite3",
                "--hidden-import", "csv",
                "--hidden-import", "ctypes",
                "--hidden-import", "json",
                "--hidden-import", "shutil",
            ]
            if self.onefile:
                args.append("--onefile")
            if not self.console:
                args.append("--windowed")

            self.log_signal.emit(f"Running PyInstaller...")
            self.log_signal.emit(f"Command: pyinstaller {' '.join(args)}")

            import PyInstaller.__main__
            old_stdout = sys.stdout
            old_stderr = sys.stderr

            class StreamCapture:
                def __init__(self, signal):
                    self.signal = signal
                    self.buf = ""

                def write(self, text):
                    self.buf += text
                    if "\n" in self.buf:
                        lines = self.buf.split("\n")
                        for line in lines[:-1]:
                            if line.strip():
                                self.signal.emit(line.strip())
                        self.buf = lines[-1]

                def flush(self):
                    if self.buf.strip():
                        self.signal.emit(self.buf.strip())
                        self.buf = ""

            capture = StreamCapture(self.log_signal)
            sys.stdout = capture
            sys.stderr = capture

            try:
                PyInstaller.__main__.run(args)
            finally:
                sys.stdout = old_stdout
                sys.stderr = old_stderr

            exe_name = "TimeRecord.exe"
            exe_path = Path(self.output_dir) / exe_name
            if exe_path.exists():
                self.log_signal.emit(f"\nBuild successful!")
                self.log_signal.emit(f"Output: {exe_path}")
                self.done_signal.emit(True, str(exe_path))
            else:
                self.log_signal.emit(f"\nBuild may have failed. Check output above.")
                self.done_signal.emit(False, str(self.output_dir))

        except Exception as e:
            self.log_signal.emit(f"Build error: {e}")
            self.done_signal.emit(False, str(e))


class BuildDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TimeRecord - 构建安装程序")
        self.setFixedSize(600, 520)
        self._build_active = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Title
        title = QLabel("TimeRecord 构建工具")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        layout.addWidget(title)

        desc = QLabel("将应用打包为独立的 .exe 文件")
        desc.setStyleSheet("color: #888; font-size: 13px;")
        layout.addWidget(desc)

        # Output directory
        output_group = QGroupBox("输出目录")
        output_group.setFont(QFont("Microsoft YaHei", 12))
        output_lo = QVBoxLayout(output_group)

        dir_row = QHBoxLayout()
        self._dir_edit = QLineEdit()
        self._dir_edit.setPlaceholderText("选择 .exe 文件的保存位置...")
        self._dir_edit.setFixedHeight(36)
        default_dir = str(Path.home() / "Desktop" / "TimeRecord")
        self._dir_edit.setText(default_dir)
        dir_row.addWidget(self._dir_edit)

        browse_btn = QPushButton("浏览...")
        browse_btn.setFixedSize(80, 36)
        browse_btn.clicked.connect(self._browse_dir)
        dir_row.addWidget(browse_btn)
        output_lo.addLayout(dir_row)
        layout.addWidget(output_group)

        # Options
        options_group = QGroupBox("打包选项")
        options_group.setFont(QFont("Microsoft YaHei", 12))
        options_lo = QVBoxLayout(options_group)

        self._onefile_cb = QCheckBox("单文件模式 (推荐 — 打包为单个 .exe)")
        self._onefile_cb.setChecked(True)
        self._onefile_cb.setFont(QFont("Microsoft YaHei", 11))
        options_lo.addWidget(self._onefile_cb)

        self._noconsole_cb = QCheckBox("隐藏控制台窗口 (桌面应用)")
        self._noconsole_cb.setChecked(True)
        self._noconsole_cb.setFont(QFont("Microsoft YaHei", 11))
        options_lo.addWidget(self._noconsole_cb)
        layout.addWidget(options_group)

        # Build button
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self._build_btn = QPushButton("开始构建")
        self._build_btn.setFixedSize(140, 44)
        self._build_btn.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        self._build_btn.setStyleSheet(
            "QPushButton { background-color: #4A90D9; border: none; "
            "border-radius: 8px; color: #fff; }"
            "QPushButton:hover { background-color: #5aa0e9; }"
            "QPushButton:disabled { background-color: #555; color: #888; }")
        self._build_btn.clicked.connect(self._start_build)
        btn_row.addWidget(self._build_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Log output
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setFont(QFont("Consolas", 10))
        self._log.setStyleSheet(
            "QTextEdit { background-color: #12121f; border: 1px solid #3a3a5c; "
            "border-radius: 6px; color: #ccc; padding: 8px; }")
        self._log.setPlaceholderText("构建日志将在此显示...")
        layout.addWidget(self._log)

        # Open folder hint
        self._open_btn = QPushButton("打开输出目录")
        self._open_btn.setFixedHeight(36)
        self._open_btn.setVisible(False)
        self._open_btn.clicked.connect(self._open_output)
        layout.addWidget(self._open_btn)

    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出目录", self._dir_edit.text())
        if d:
            self._dir_edit.setText(d)

    def _start_build(self):
        out_dir = self._dir_edit.text().strip()
        if not out_dir:
            return
        self._build_active = True
        self._build_btn.setEnabled(False)
        self._build_btn.setText("构建中...")
        self._log.clear()
        self._open_btn.setVisible(False)
        self._thread = BuildThread(
            out_dir,
            onefile=self._onefile_cb.isChecked(),
            console=not self._noconsole_cb.isChecked(),
        )
        self._thread.log_signal.connect(self._append_log)
        self._thread.done_signal.connect(self._on_done)
        self._thread.start()

    def _append_log(self, text):
        self._log.append(text)

    def _on_done(self, success, path):
        self._build_active = False
        self._build_btn.setEnabled(True)
        self._build_btn.setText("开始构建")
        if success:
            self._output_path = path
            self._open_btn.setVisible(True)

    def _open_output(self):
        if hasattr(self, '_output_path'):
            p = str(Path(self._output_path).parent)
            os.startfile(p)

    def closeEvent(self, event):
        if self._build_active:
            event.ignore()
            return
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    dlg = BuildDialog()
    dlg.show()
    app.exec()


if __name__ == "__main__":
    main()
