import os
import sys
import tempfile
from pathlib import Path

# Must run before any rcpt module is imported: isolate DB, vault key and JWT secret from the developer's machine.
_tmp = tempfile.mkdtemp(prefix="rcpt-tests-")
os.environ["RCPT_DB_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["RCPT_HOME"] = _tmp
os.environ["RCPT_JWT_SECRET"] = "test-secret-not-for-production-0123456789abcdef"
os.environ.setdefault("RCPT_VAULT_KEY", "Zm9yLXRlc3RzLW9ubHktMzItYnl0ZXMtbG9uZy1rZXk=")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
