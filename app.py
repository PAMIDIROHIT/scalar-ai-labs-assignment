"""
Top-level Web Application Runner for DocShield.

Authored by Rohit.
"""

import os
from src.web.server import app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    app.run(host="0.0.0.0", port=port, debug=False)
