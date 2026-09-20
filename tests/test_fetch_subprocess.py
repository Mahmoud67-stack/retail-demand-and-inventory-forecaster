import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

from retail_forecaster import COLS


def test_fetch_command_runs_offline_in_clean_directory(tmp_path):
    stub = tmp_path / "stub"
    stub.mkdir()
    (stub / "ucimlrepo.py").write_text(
        """import pandas as pd

class _Data:
    features = pd.DataFrame(
        [[\"1\", \"SKU-CLI\", \"item\", 2, \"2024-01-01\", 1.5, \"7\", \"UK\"]],
        columns=[\"InvoiceNo\", \"StockCode\", \"Description\", \"Quantity\", \"InvoiceDate\", \"UnitPrice\", \"CustomerID\", \"Country\"],
    )

class _Dataset:
    data = _Data()

def fetch_ucirepo(*, id):
    assert id == 352
    return _Dataset()
""",
        encoding="utf-8",
    )
    script = Path(__file__).resolve().parents[1] / "retail_forecaster.py"
    out = tmp_path / "work" / "raw.csv"
    out.parent.mkdir()
    env = os.environ.copy()
    # Prepend the stub so the offline ucimlrepo is importable while preserving the
    # interpreter's existing module search path (e.g. installed pandas).
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join([p for p in (str(stub), existing) if p])
    subprocess.check_call(
        [sys.executable, str(script), "fetch", "--output", str(out)],
        cwd=out.parent,
        env=env,
    )
    fetched = pd.read_csv(out)
    assert list(fetched.columns) == COLS
    assert fetched.loc[0, "StockCode"] == "SKU-CLI"
