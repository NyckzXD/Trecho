"""Grava os XMLs de exemplo em ../exemplos para testar o upload manualmente."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.exemplos import gerar, zip_xmls  # noqa: E402

destino = pathlib.Path(__file__).resolve().parents[2] / "exemplos"
destino.mkdir(parents=True, exist_ok=True)
arquivos = gerar()
(destino / "xmls_cte_mdfe.zip").write_bytes(zip_xmls(arquivos))
print(f"{len(arquivos)} XMLs gravados em {destino / 'xmls_cte_mdfe.zip'}")
