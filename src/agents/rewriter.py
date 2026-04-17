import os
import json
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import JsonOutputParser
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '..', '.env'))

class RewriterAgent:
    def __init__(self):
        # We use temperature 0 for medical precision
        self.llm = ChatOpenAI(model="gpt-4o", api_key=os.getenv("OPENAI_API_KEY"), temperature=0)
        self.parser = JsonOutputParser()

    def normalize(self, note):
        prompt = f"""
        You are a clinical data extractor. Extract the following from the note:
        - intervention (string)
        - creatinine (float)
        - urine_output (float)
        
        Return ONLY a JSON object.
        Note: "{note}"
        """
        # Senior Move: Ensure the response is parsed into a DICT, not a STR
        res = self.llm.invoke(prompt)
        try:
            return self.parser.parse(res.content)
        except:
            # Fallback if the LLM gets talkative
            return {"intervention": "unknown", "creatinine": 0.0, "urine_output": 0.0}