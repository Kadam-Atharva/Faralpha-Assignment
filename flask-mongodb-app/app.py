from flask import Flask, request, jsonify
from pymongo import MongoClient
from urllib.parse import quote_plus
from dotenv import load_dotenv
from datetime import datetime
import os

load_dotenv()

app = Flask(__name__)

mongo_uri = os.environ.get("MONGODB_URI")
if not mongo_uri:
    mongo_user = os.environ.get("MONGO_USER")
    mongo_pass = os.environ.get("MONGO_PASSWORD")
    mongo_host = os.environ.get("MONGO_HOST", "mongodb-service:27017")
    if mongo_user and mongo_pass:
        mongo_uri = f"mongodb://{quote_plus(mongo_user)}:{quote_plus(mongo_pass)}@{mongo_host}/flask_db?authSource=admin"
    else:
        mongo_uri = "mongodb://localhost:27017/"

client = MongoClient(mongo_uri)

db = client.flask_db

collection = db.data

@app.route('/')
def index():
    return f"Welcome to the Flask app! The current time is: {datetime.now()}"


@app.route('/data', methods=['GET', 'POST'])
def data(): 
    if request.method == 'POST':
        data = request.get_json()
        collection.insert_one(data)
        return jsonify({"status": "Data inserted"}), 201
    elif request.method == 'GET':
        data = list(collection.find({}, {"_id": 0}))
        return jsonify(data), 200
        
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)