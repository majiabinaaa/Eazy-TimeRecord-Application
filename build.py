"""
Build script for TimeRecord.
Run: python build.py
Output: dist/TimeRecord.exe
"""
import sys
import os


def build():
    # Ensure we're in the project root
    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)

    # Clean previous builds
    import shutil
    for d in ["build", "dist"]:
        if os.path.exists(d):
            shutil.rmtree(d)

    # PyInstaller args
    args = [
        "main.py",
        "--name=TimeRecord",
        "--onefile",
        "--windowed",
        "--noconsole",
        "--clean",
        "--add-data", f"app{os.pathsep}app",
        "--hidden-import", "PySide6.QtCore",
        "--hidden-import", "PySide6.QtGui",
        "--hidden-import", "PySide6.QtWidgets",
        "--hidden-import", "sqlite3",
        "--icon=NONE",
    ]

    # Run PyInstaller
    import PyInstaller.__main__
    PyInstaller.__main__.run(args)

    print("\n" + "=" * 50)
    print("Build complete! Output: dist/TimeRecord.exe")
    print("=" * 50)


if __name__ == "__main__":
    build()
