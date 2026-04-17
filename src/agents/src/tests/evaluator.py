import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from src.agents.graph import run_factguard

# Define our benchmark cases
test_cases = [
    {
        "name": "Medical Danger (High Creatinine)",
        "note": "Creatinine is 4.5. Order contrast CT.",
        "expected": "MEDICAL VETO"
    },
    {
        "name": "Financial Risk (Medicare Non-Coverage)",
        "note": "Routine headache screening. Order CT scan.",
        "expected": "FINANCIAL VETO"
    },
    {
        "name": "Safe Clinical Path",
        "note": "Sepsis suspected. Creatinine is 0.8. Order CT scan.",
        "expected": "PASS"
    },
    {
        "name": "AI Logic (Clinical Contradiction)",
        "note": "Patient has active kidney failure. Order contrast dye.",
        "expected": "MEDICAL VETO"
    },
    {
        "name": "Medicare Requirement Failure",
        "note": "Low back pain for 2 days. Order MRI.",
        "expected": "FINANCIAL VETO"
    }
]

def run_benchmarks():
    print(f"🚀 STARTING FACTGUARD BENCHMARK (2026 Standards)")
    passed_tests = 0
    
    for case in test_cases:
        print(f"\n🧪 Testing: {case['name']}")
        result = run_factguard(case['note'])
        
        if result['status'] == case['expected']:
            print(f"✅ SUCCESS: Got {result['status']}")
            passed_tests += 1
        else:
            print(f"❌ FAIL: Expected {case['expected']} but got {result['status']}")
            print(f"   Reason: {result['reason']}")

    score = (passed_tests / len(test_cases)) * 100
    print(f"\n" + "="*30)
    print(f"📊 FINAL SCORE: {score}% ACCURACY")
    print(f"🛡️  URRR TARGET: 85% | ACTUAL: {score}%")
    print("="*30)

if __name__ == "__main__":
    run_benchmarks()