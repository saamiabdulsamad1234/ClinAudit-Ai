import json
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance

# Credentials
QDRANT_URL = "https://REDACTED-CLUSTER.cloud.qdrant.io:6333"
QDRANT_API_KEY = "REDACTED_QDRANT_API_KEY"

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, check_compatibility=False)
collection_name = "mimic_universe"

if not client.collection_exists(collection_name):
    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=3, distance=Distance.COSINE)
    )

filename = 'bquxjob_22dcb4da_19c2678c745.json'

try:
    with open(filename, 'r') as f:
        content = f.read().strip()
        # Handle Standard JSON (List of dicts)
        if content.startswith('['):
            raw_data = json.loads(content)
        # Handle Single Object (like your Service Key or a single record)
        elif content.startswith('{'):
            try:
                # Try JSONL first
                raw_data = [json.loads(line) for line in content.splitlines() if line.strip()]
            except:
                # Fallback to single object
                raw_data = [json.loads(content)]
        
        points = []
        for i, data in enumerate(raw_data):
            # The "Veto" logic relies on these three numbers
            vector = [
                float(data.get('peak_creatinine', 0)), 
                float(data.get('min_urine_output', 0)), 
                float(data.get('hadm_id', 0)) % 1000
            ]
            points.append(PointStruct(id=i, vector=vector, payload=data))

        client.upsert(collection_name=collection_name, points=points)
        print(f"🚀 Success! {len(points)} trajectories uploaded to AWS.")

except Exception as e:
    print(f"❌ Error: {e}")
    print("If you see 'key error', the file doesn't have clinical data in it.")