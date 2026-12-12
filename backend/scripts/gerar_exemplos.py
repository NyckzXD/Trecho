"""Grava os arquivos de exemplo em ../exemplos para testar o upload manualmente."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.exemplos import gerar, zip_xmls  # noqa: E402

destino = pathlib.Path(__file__).resolve().parents[2] / "exemplos"
(destino / "xmls").mkdir(parents=True, exist_ok=True)
arquivos, planilha = gerar()
for nome, conteudo in arquivos.items():
    (destino / "xmls" / nome).write_bytes(conteudo)
(destino / "xmls_lote.zip").write_bytes(zip_xmls(arquivos))
(destino / "controle_fretes.xlsx").write_bytes(planilha)
print(f"{len(arquivos)} XMLs + zip + planilha gravados em {destino}")
