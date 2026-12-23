"""Lancement : python -m dpo_news"""
import logging
import os

import uvicorn

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
hote, port = os.environ.get("DPO_HOTE", "127.0.0.1"), int(os.environ.get("DPO_PORT", "8000"))
print(f"DPO News : http://{hote}:{port}")
# Délai court : les connexions du flux temps réel restent ouvertes et bloqueraient l'arrêt.
uvicorn.run("dpo_news.app:app", host=hote, port=port, log_level="warning", timeout_graceful_shutdown=2)
