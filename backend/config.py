import os

from dotenv import load_dotenv

load_dotenv()

WINDY_API_KEY = os.getenv("WINDY_API_KEY")
