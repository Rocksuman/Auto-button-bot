from pymongo import AsyncMongoClient
from config import MONGO

client = AsyncMongoClient(MONGO)

channels = client.auto_buttons.channels
sessions = client.auto_buttons.sessions
albums = client.auto_buttons.albums
saved_posts = client.auto_buttons.saved_posts
original_posts = client.auto_buttons.original_posts
global_settings = client.auto_buttons.global_settings
