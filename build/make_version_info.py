"""Write build/version_info.txt (the exe's Properties → Details) from chessreview.__version__."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from chessreview import __version__  # noqa: E402

nums = tuple(int(x) for x in __version__.split(".")) + (0,)
text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Chess Review'),
      StringStruct('FileDescription', 'Chess Review'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'ChessReview'),
      StringStruct('LegalCopyright', 'GPL-3.0'),
      StringStruct('OriginalFilename', 'ChessReview.exe'),
      StringStruct('ProductName', 'Chess Review'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
(HERE / "version_info.txt").write_text(text, encoding="utf-8")
print("version_info.txt for", __version__)
