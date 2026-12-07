import os
from dotenv import load_dotenv
load_dotenv()
TOKEN=os.environ['BOT_TOKEN']
MONGO=os.environ['MONGO_URI']
BASE=os.environ.get('WEBHOOK_BASE_URL') or os.environ.get('RENDER_EXTERNAL_URL','')
SECRET=os.environ['WEBHOOK_SECRET']
