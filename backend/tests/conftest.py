import os
import pathlib
import tempfile

_db = pathlib.Path(tempfile.mkdtemp()) / "teste.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_db.as_posix()}"
