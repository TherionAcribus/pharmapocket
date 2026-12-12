import os
from pathlib import Path

from django.core.asgi import get_asgi_application
from dotenv import load_dotenv

project_root = Path(__file__).resolve().parent.parent
load_dotenv(project_root / ".env")

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pharmapocket.settings")

application = get_asgi_application()
