# Recette PyInstaller : un dossier autonome avec Tiroir.exe, sans Python à installer.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

RACINE = Path(SPECPATH).parent
sys.path.insert(0, str(RACINE))
from tiroir import __version__  # noqa: E402

crochets = []
if essai := os.environ.get("TIROIR_VERSION_ESSAI"):  # construire.ps1 -Essai : la même application sous un autre numéro
    __version__ = essai
    crochets = [str(Path(workpath) / "version_essai.py")]  # noqa: F821
    Path(workpath).mkdir(parents=True, exist_ok=True)  # noqa: F821
    Path(crochets[0]).write_text(f'import tiroir\ntiroir.__version__ = "{essai}"\n', "utf-8")

nombres = tuple(int(x) for x in __version__.split(".")) + (0,)
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nombres, prodvers=nombres),
    kids=[
        StringFileInfo([StringTable("040C04B0", [
            StringStruct("FileDescription", "Tiroir"), StringStruct("ProductName", "Tiroir"), StringStruct("FileVersion", __version__),
            StringStruct("ProductVersion", __version__), StringStruct("OriginalFilename", "Tiroir.exe"), StringStruct("InternalName", "Tiroir"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x040C, 0x04B0])]),
    ],
)

AUTRES_MOTEURS = ("torch", "paddle", "openvino", "mnn", "tensorrt")
a = Analysis(
    [str(RACINE / "lancer.py")],
    pathex=[str(RACINE)],
    datas=[(str(RACINE / "tiroir/web"), "tiroir/web"), (str(RACINE / "tiroir/icone.ico"), "tiroir"), (str(RACINE / "tiroir/icone-point.ico"), "tiroir"), (str(RACINE / "CHANGELOG.md"), "tiroir"), *collect_data_files("rapidocr")],
    hiddenimports=collect_submodules("rapidocr", filter=lambda n: not any(m in n for m in AUTRES_MOTEURS)),
    runtime_hooks=crochets,
    excludes=["pytest", "playwright", "fpdf", "fontTools", "setuptools", "pip", "matplotlib", "IPython", "PyInstaller", "onnxruntime.quantization",
              "onnxruntime.transformers", "onnxruntime.tools", "onnx", "tokenizers", "huggingface_hub", "hf_xet", "comtypes.test"],
)
# bibliothèques chargées seulement au besoin : leur absence ne se verrait que chez l'utilisateur
if absentes := {"olefile", "comtypes", "comtypes.automation"} - {n for n, *_ in a.pure}:
    raise SystemExit(f"Il manque dans le programme : {', '.join(sorted(absentes))}")
# la lecture vidéo d'OpenCV (30 Mo) et les langues de la boîte de dialogue ne servent pas
a.binaries = [b for b in a.binaries if "opencv_videoio_ffmpeg" not in b[0]]
a.datas = [d for d in a.datas if not any(x in d[0].replace("\\", "/") for x in ("tzdata", "_tk_data/images", "_tk_data/msgs", "_tcl_data/msgs"))]

exe = EXE(
    PYZ(a.pure), a.scripts, [("X utf8=1", None, "OPTION")],
    exclude_binaries=True, name="Tiroir", console=False, upx=False, icon=str(RACINE / "tiroir/icone.ico"), version=version,
)
COLLECT(exe, a.binaries, a.datas, upx=False, name="Tiroir")
