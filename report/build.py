"""Compile the EN and HU Typst reports to PDF with the pip-installed `typst` compiler."""
import sys
from pathlib import Path
import typst

here = Path(__file__).resolve().parent
root = here.parent
for name in ("report_en", "report_hu"):
    out = here / f"{name}.pdf"
    typst.compile(str(here / f"{name}.typ"), output=str(out), root=str(root))
    print("wrote", out)
