# Copyright (c) 2025 devgagan : https://github.com/devgaganin.
# Licensed under the GNU General Public License v3.0.
# See LICENSE file in the repository root for full license text.

import os
from flask import Flask, render_template
from config import BOT_NAME

app = Flask(__name__)


@app.route("/")
def welcome():
    return render_template("welcome.html")


@app.route("/health")
def health():
    return {"status": "ok", "bot": BOT_NAME}, 200


if __name__ == "__main__":
    # Render/Koyeb inject PORT automatically; Hugging Face Spaces defaults to 7860.
    port = int(os.environ.get("PORT", 7860))
    app.run(host="0.0.0.0", port=port)
