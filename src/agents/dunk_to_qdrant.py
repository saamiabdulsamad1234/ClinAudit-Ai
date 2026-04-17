import json
import os
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance
from dotenv import load_dotenv

load_dotenv()

# Connect to your AWS Cluster using the .env keys
client = QdrantClient(
    url=os.getenv("QDRANT_URL"), 
    api_key=os.getenv("QDRANT_API_KEY")
)

# Initialize the collection
collection_name = "mimic_universe"
client.recreate_collection(
    collection_name=collection_name,
    vectors_config=VectorParams(size=3, distance=Distance.COSINE)
)

points = []
with open('trajectory_results.jsonl', 'r') as f:
    for i, line in enumerate(f):
        data = json.loads(line)
        # Vector: [Peak Creatinine, Min Urine Output, Admission ID Tail]
        vector = [
            float(data['peak_creatinine']), 
            float(data['min_urine_output']), 
            float(data['hadm_id']) % 1000
        ]
        
        points.append(PointStruct(id=i, vector=vector, payload=data))

# The Final Dunk
client.upsert(collection_name=collection_name, points=points)
print(f"Success! {len(points)} clinical trajectories are now live in AWS Qdrant.")