import os
import tempfile

# Keep tests off the real database; must be set before app.db is imported.
os.environ["XENMETA_DATA_DIR"] = tempfile.mkdtemp(prefix="xenmeta-test-")
